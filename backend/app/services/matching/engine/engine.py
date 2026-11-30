"""MatchingEngine：引擎對外唯一入口 run(units, rooms, params) -> MatchingOutput。"""
from __future__ import annotations

from collections import defaultdict

from .allocator import GreedyAllocator
from .feasibility import FeasibilityChecker
from .improver import SwapImprover
from .params import EngineParams
from .scorer import Scorer
from .types import (
    Assignment,
    Group,
    InfeasibleError,
    MatchingOutput,
    MatchingUnit,
    QualityReport,
    RoomSlot,
)


class BedAssigner:
    """依申請時間指派床號；申請時間相同（同隊成員）時依學號排序。"""

    def assign(self, groups: list[Group]) -> list[Assignment]:
        out: list[Assignment] = []
        for g in sorted(groups, key=lambda g: g.room.sort_key()):
            people = sorted(
                ((u.submitted_at, sid, u) for u in g.units for sid in u.student_ids),
                key=lambda t: (t[0], t[1]),
            )
            for (_, sid, u), bed_id in zip(people, g.room.bed_ids):
                out.append(Assignment(sid, u.unit_id, g.room.dormitory_id, g.room.room_id, bed_id))
        return out


class MatchingEngine:
    def __init__(self, params: EngineParams | None = None):
        self.params = params or EngineParams()

    def run(self, units: list[MatchingUnit], rooms: list[RoomSlot],
            params: EngineParams | None = None) -> MatchingOutput:
        p = params or self.params
        scorer = Scorer(p)
        checker = FeasibilityChecker()

        by_gender_units = self._split_by_gender(units)
        by_gender_rooms: dict[str, list[RoomSlot]] = defaultdict(list)
        for r in rooms:
            by_gender_rooms[r.gender].append(r)

        # 步驟 1～2：載入與可行性檢查（全部性別都檢查完才一起回報）
        shortages = []
        for gender in sorted(by_gender_units):
            shortages += checker.check(by_gender_units[gender], by_gender_rooms.get(gender, []), gender)
        if shortages:
            raise InfeasibleError(shortages)

        all_groups: list[Group] = []
        for gender in sorted(by_gender_units):
            allocator = GreedyAllocator(scorer, p)
            groups = allocator.allocate(by_gender_units[gender], by_gender_rooms[gender])
            SwapImprover(scorer, p, allocator).improve(groups)
            all_groups += groups

        assignments = BedAssigner().assign(all_groups)
        report = self._report(all_groups, units, rooms, scorer)
        return MatchingOutput(assignments=assignments, report=report)

    @staticmethod
    def _split_by_gender(units: list[MatchingUnit]) -> dict[str, list[MatchingUnit]]:
        out: dict[str, list[MatchingUnit]] = defaultdict(list)
        for u in sorted(units, key=MatchingUnit.sort_key):
            out[u.gender].append(u)
        return out

    @staticmethod
    def _report(groups: list[Group], units: list[MatchingUnit], rooms: list[RoomSlot],
                scorer: Scorer) -> QualityReport:
        total = sum(u.size for u in units)
        rep = QualityReport(total_students=total, rooms_used=len(groups))
        first = 0
        compat_values = []
        for g in groups:
            if scorer.room_incompatible_pairs(g.units) > 0:
                rep.incompatible_rooms += 1
            if g.capacity == 1:
                rep.single_rooms_used += 1
            rep.empty_beds += g.vacancy
            if len({u.priority for u in g.units}) > 1:
                rep.cross_priority_rooms += 1
            for u in g.units:
                d = g.room.dormitory_id
                if d not in u.preferences:
                    rep.unpreferred_count += u.size
                elif u.preferences[0] == d:
                    first += u.size
            pairs = scorer.room_pair_count(g.units)
            if pairs:
                compat_values.append(scorer.room_compat_sum(g.units) / pairs)
        rep.unused_beds_total = sum(len(r.bed_ids) for r in rooms) - total
        rep.first_choice_rate = round(first / total, 4) if total else 0.0
        rep.avg_compatibility = round(sum(compat_values) / len(compat_values), 4) if compat_values else 0.0
        return rep
