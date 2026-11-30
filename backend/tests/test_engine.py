from datetime import datetime

import pytest

from app.services.matching.validator import ResultValidator
from app.services.matching.engine import (
    PRIORITY_INTEREST,
    PRIORITY_LIFESTYLE,
    Assignment,
    EngineParams,
    InfeasibleError,
    MatchingEngine,
    MatchingUnit,
    RoomSlot,
    Scorer,
)
from tests.factories import make_rooms, make_units

MALE_DORMS, FEMALE_DORMS = [1, 2, 3], [4, 5, 6]


def campus(seed=1, scale=1):
    units = make_units("男", MALE_DORMS, 60 * scale, 10 * scale, 4 * scale, 3 * scale, seed=seed) \
        + make_units("女", FEMALE_DORMS, 50 * scale, 12 * scale, 3 * scale, 2 * scale,
                     seed=seed + 1, start_unit_id=100000, sid_prefix="F")
    rooms = make_rooms("男", MALE_DORMS, 12 * scale, 6 * scale, 4 * scale) \
        + make_rooms("女", FEMALE_DORMS, 12 * scale, 6 * scale, 4 * scale,
                     start_room_id=100000, start_bed_id=100000)
    return units, rooms


def test_everyone_gets_a_bed_and_validator_passes():
    units, rooms = campus()
    out = MatchingEngine().run(units, rooms)
    assert ResultValidator().validate(out.assignments, units, rooms) == []
    assert len(out.assignments) == sum(u.size for u in units)
    assert out.report.total_students == len(out.assignments)


def test_deterministic_same_input_same_output():
    units, rooms = campus(seed=7)
    a = MatchingEngine().run(units, rooms)
    b = MatchingEngine().run(list(reversed(units)), list(reversed(rooms)))
    assert a.assignments == b.assignments
    assert a.report == b.report


def test_teams_never_split():
    units, rooms = campus(seed=3)
    out = MatchingEngine().run(units, rooms)
    room_of = {a.student_id: a.room_id for a in out.assignments}
    for u in units:
        assert len({room_of[s] for s in u.student_ids}) == 1


def test_infeasible_reports_missing_room_type():
    units = make_units("男", MALE_DORMS, 0, 0, 0, 5)       # 5 支 4 人隊伍
    rooms = make_rooms("男", MALE_DORMS[:1], 3, 10, 10)   # 只有 3 間 4 人房
    with pytest.raises(InfeasibleError) as e:
        MatchingEngine().run(units, rooms)
    assert any(s.room_capacity == 4 for s in e.value.shortages)


def test_tight_capacity_still_feasible():
    # 2 人隊伍很多、4 人房剛好夠：必須靠合併 2 人隊伍才放得下
    units = make_units("女", FEMALE_DORMS, 2, 8, 0, 0, seed=11)
    rooms = make_rooms("女", FEMALE_DORMS[:1], 4, 0, 2)   # 16 + 2 = 18 床，18 人
    out = MatchingEngine().run(units, rooms)
    assert ResultValidator().validate(out.assignments, units, rooms) == []
    assert out.report.empty_beds == 0


def _unit(uid, interests, lifestyle, priority=PRIORITY_INTEREST, prefs=(1, 2, 3), minute=0):
    return MatchingUnit(uid, (f"A{uid:03d}",), "男", frozenset(interests), tuple(lifestyle),
                        priority, prefs, datetime(2026, 9, 1, 9, minute))


def test_incompatible_students_not_roomed_together_when_rooms_allow():
    same = ["a"] * 7
    diff = ["z"] * 7
    units = [
        _unit(1, {1, 2, 3}, same, minute=0),
        _unit(2, {1, 2, 3}, same, minute=1),
        _unit(3, {9}, diff, minute=2),   # 和 1、2 完全不相容
    ]
    rooms = [RoomSlot(1, 1, "101", "男", 2, (1, 2)), RoomSlot(2, 1, "102", "男", 2, (3, 4))]
    out = MatchingEngine().run(units, rooms)
    room_of = {a.student_id: a.room_id for a in out.assignments}
    assert room_of["A001"] == room_of["A002"] != room_of["A003"]
    assert out.report.incompatible_rooms == 0


def test_single_rooms_used_last():
    units = [_unit(i, {1, 2}, ["a"] * 7, minute=i) for i in range(1, 5)]
    rooms = [RoomSlot(1, 1, "101", "男", 4, (1, 2, 3, 4))] + \
        [RoomSlot(10 + i, 1, f"2{i}", "男", 1, (100 + i,)) for i in range(4)]
    out = MatchingEngine().run(units, rooms)
    assert out.report.single_rooms_used == 0
    assert {a.room_id for a in out.assignments} == {1}


def test_dorm_preference_respected_when_possible():
    units = [_unit(1, {1}, ["a"] * 7, prefs=(2, 1, 3))]
    rooms = [RoomSlot(1, 1, "101", "男", 1, (1,)), RoomSlot(2, 2, "201", "男", 1, (2,))]
    out = MatchingEngine().run(units, rooms)
    assert out.assignments[0].dormitory_id == 2
    assert out.report.first_choice_rate == 1.0


def test_scorer_priority_rules():
    s = Scorer(EngineParams())
    a = _unit(1, {1, 2, 3, 4}, ["x"] * 7, PRIORITY_INTEREST)
    b = _unit(2, {1, 2, 3, 4}, ["y"] * 7, PRIORITY_INTEREST)
    c = _unit(3, {1, 2, 3, 4}, ["y"] * 7, PRIORITY_LIFESTYLE)
    d = _unit(4, {1, 2, 3, 4}, ["y"] * 7, PRIORITY_LIFESTYLE)
    assert s.interest_score(a, b) == 4 and s.lifestyle_score(a, b) == 0
    assert s.pair_score(a, b) == pytest.approx(0.7 * 4 / 11)       # 同為興趣為主
    assert s.pair_score(a, c) == pytest.approx(0.5 * 4 / 11)       # 跨偏好各半
    assert s.pair_score(c, d) == pytest.approx(0.7 * 1 + 0.3 * 4 / 11)
    e = _unit(5, {9}, ["y"] + ["q"] * 6)
    assert not s.is_compatible(a, e)   # 0 + 0 <= 1


def test_validator_catches_violations():
    units = [MatchingUnit(1, ("T1", "T2"), "男", frozenset({1}), ("a",) * 7, PRIORITY_INTEREST,
                          (1, 2, 3), datetime(2026, 9, 1))]
    rooms = [RoomSlot(1, 1, "101", "男", 2, (1, 2)), RoomSlot(2, 1, "102", "女", 1, (3,))]
    bad = [Assignment("T1", 1, 1, 1, 1), Assignment("T2", 1, 1, 2, 3)]
    rules = {v.rule for v in ResultValidator().validate(bad, units, rooms)}
    assert {"隊伍同房", "性別相符"} <= rules


def test_params_unknown_key_rejected():
    with pytest.raises(ValueError):
        EngineParams.from_dict({"no_such_param": 1})
