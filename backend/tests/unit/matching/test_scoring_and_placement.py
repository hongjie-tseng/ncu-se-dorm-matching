"""媒合引擎：相容度計分、分步安排與床位指派（純函式庫，不需資料庫）。"""
from datetime import datetime

from app.services.matching.engine import MatchingEngine, MatchingUnit, RoomSlot
from app.services.matching.engine.params import EngineParams
from app.services.matching.engine.scorer import Scorer
from app.services.matching.engine.types import PRIORITY_INTEREST, PRIORITY_LIFESTYLE

SAME, DIFF = ("a",) * 7, ("z",) * 7


def unit(uid, interests=(1, 2), lifestyle=SAME, priority=PRIORITY_INTEREST, students=None, gender="男"):
    return MatchingUnit(uid, students or (f"S{uid:03d}",), gender, frozenset(interests), lifestyle, priority,
                        (1, 2, 3), datetime(2026, 9, 1, 9, uid % 60))


def rooms():
    out, bed = [], 1
    for room_id, gender, cap in ((1, "男", 4), (2, "男", 2), (3, "男", 2), (4, "女", 4), (5, "女", 2)):
        out.append(RoomSlot(room_id, 1 if gender == "男" else 4, str(100 + room_id), gender, cap,
                            tuple(range(bed, bed + cap))))
        bed += cap
    return out


def population():
    units = [unit(1, students=("T1", "T2", "T3"))]
    units += [unit(i, interests=(i % 5, (i + 1) % 5)) for i in range(2, 6)]
    units += [unit(i, gender="女") for i in range(10, 14)]
    return units


def test_interest_and_lifestyle_scores_count_matches():
    u, v = unit(1, (1, 2, 3)), unit(2, (2, 3, 4), ("a",) * 5 + ("z",) * 2)
    assert Scorer.interest_score(u, v) == 2
    assert Scorer.lifestyle_score(u, v) == 5


def test_pair_score_uses_primary_item_of_shared_priority():
    s = Scorer(EngineParams())
    by_interest = s.pair_score(unit(1, (1, 2, 3)), unit(2, (1, 2, 3), DIFF))
    s2 = Scorer(EngineParams())
    by_life = s2.pair_score(unit(1, (1, 2, 3), priority=PRIORITY_LIFESTYLE),
                            unit(2, (1, 2, 3), DIFF, priority=PRIORITY_LIFESTYLE))
    p = EngineParams()
    assert by_interest == p.primary_weight * (3 / 11)
    assert by_life == p.secondary_weight * (3 / 11)


def test_pair_score_is_symmetric_across_priorities():
    u, v = unit(1, (1,)), unit(2, (1,), priority=PRIORITY_LIFESTYLE)
    assert Scorer(EngineParams()).pair_score(u, v) == Scorer(EngineParams()).pair_score(v, u)


def test_every_student_gets_one_bed_inside_the_assigned_room():
    slots = rooms()
    out = MatchingEngine().run(population(), slots)
    by_room = {r.room_id: r for r in slots}
    assert len({a.student_id for a in out.assignments}) == len(out.assignments) == 11
    assert len({a.bed_id for a in out.assignments}) == 11
    assert all(a.bed_id in by_room[a.room_id].bed_ids for a in out.assignments)


def test_team_shares_room_and_gender_is_separated():
    slots = rooms()
    out = MatchingEngine().run(population(), slots)
    by_room = {r.room_id: r for r in slots}
    assert len({a.room_id for a in out.assignments if a.student_id in ("T1", "T2", "T3")}) == 1
    female = {f"S{i:03d}" for i in range(10, 14)}
    assert all(by_room[a.room_id].gender == ("女" if a.student_id in female else "男") for a in out.assignments)


def test_same_input_gives_same_result_regardless_of_order():
    first = MatchingEngine().run(population(), rooms())
    again = MatchingEngine().run(list(reversed(population())), list(reversed(rooms())))
    key = lambda o: sorted((a.student_id, a.room_id, a.bed_id) for a in o.assignments)  # noqa: E731
    assert key(first) == key(again)
