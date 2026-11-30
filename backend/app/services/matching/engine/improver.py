"""SwapImprover：兩兩交換改良（文件 C 步驟 9）。

兩種交換，都只保留「整體分數變高」的交換：
  (a) 兩位個人申請者互換房間（同隊成員不參與個別交換）
  (b) 兩間同房型的房間整房換棟（隊伍房也可以，整房一起換）

is_valid_swap 確保交換後仍符合硬性限制：人數不變（只換個人 ↔ 個人）、
性別不變（引擎已按性別分開執行），且任何一間房的不相容對數都不能增加。
"""
from __future__ import annotations

from .allocator import GreedyAllocator
from .params import EngineParams
from .scorer import Scorer
from .types import Group, MatchingUnit

EPS = 1e-9


class SwapImprover:
    def __init__(self, scorer: Scorer, params: EngineParams, allocator: GreedyAllocator):
        self.s = scorer
        self.p = params
        self.alloc = allocator

    # 一位單位在某房間的貢獻（與房內其他人的相容度 + 自己的志願分數）
    def _contrib(self, u: MatchingUnit, others: list[MatchingUnit], dorm_id: int) -> float:
        compat = sum(self.s.pair_score(u, o) * u.size * o.size for o in others)
        return self.p.compat_weight * compat + self.p.dorm_weight * self.alloc.dorm_score([u], dorm_id)

    def total_score(self, groups: list[Group]) -> float:
        return sum(
            self.p.compat_weight * self.s.room_compat_sum(g.units)
            + self.p.dorm_weight * self.alloc.dorm_score(g.units, g.room.dormitory_id)
            for g in groups
        )

    def _incompat_with(self, u: MatchingUnit, others: list[MatchingUnit]) -> int:
        return sum(1 for o in others if not self.s.is_compatible(u, o))

    def is_valid_swap(self, a: MatchingUnit, ga: Group, b: MatchingUnit, gb: Group) -> bool:
        if a.size != 1 or b.size != 1 or ga is gb:
            return False
        if ga.room.gender != gb.room.gender:
            return False
        rest_a = [u for u in ga.units if u is not a]
        rest_b = [u for u in gb.units if u is not b]
        # 兩間房各自的不相容對數都不能增加
        return (self._incompat_with(b, rest_a) <= self._incompat_with(a, rest_a)
                and self._incompat_with(a, rest_b) <= self._incompat_with(b, rest_b))

    def improve(self, groups: list[Group], max_passes: int | None = None) -> int:
        """回傳實際執行的交換次數。"""
        passes = self.p.max_swap_passes if max_passes is None else max_passes
        swaps = 0
        for _ in range(passes):
            changed = self._pass_unit_swaps(groups) + self._pass_room_swaps(groups)
            swaps += changed
            if changed == 0:
                break
        return swaps

    def _pass_unit_swaps(self, groups: list[Group]) -> int:
        count = 0
        order = sorted(range(len(groups)), key=lambda i: groups[i].earliest)
        for x, i in enumerate(order):
            gi = groups[i]
            for a in sorted((u for u in gi.units if u.size == 1), key=MatchingUnit.sort_key):
                if a not in gi.units:
                    continue
                rest_a = [u for u in gi.units if u is not a]
                base_a = self._contrib(a, rest_a, gi.room.dormitory_id)
                best = None
                for j in order[x + 1:]:
                    gj = groups[j]
                    for b in gj.units:
                        if b.size != 1:
                            continue
                        rest_b = [u for u in gj.units if u is not b]
                        delta = (
                            self._contrib(b, rest_a, gi.room.dormitory_id)
                            + self._contrib(a, rest_b, gj.room.dormitory_id)
                            - base_a
                            - self._contrib(b, rest_b, gj.room.dormitory_id)
                        )
                        if delta > EPS and (best is None or delta > best[0] + EPS):
                            if self.is_valid_swap(a, gi, b, gj):
                                best = (delta, b, gj)
                if best:
                    _, b, gj = best
                    gi.units[gi.units.index(a)] = b
                    gj.units[gj.units.index(b)] = a
                    count += 1
        return count

    def _pass_room_swaps(self, groups: list[Group]) -> int:
        count = 0
        n = len(groups)
        for i in range(n):
            for j in range(i + 1, n):
                gi, gj = groups[i], groups[j]
                if gi.capacity != gj.capacity or gi.room.dormitory_id == gj.room.dormitory_id:
                    continue
                if gi.room.gender != gj.room.gender:
                    continue
                di, dj = gi.room.dormitory_id, gj.room.dormitory_id
                delta = (
                    self.alloc.dorm_score(gi.units, dj) + self.alloc.dorm_score(gj.units, di)
                    - self.alloc.dorm_score(gi.units, di) - self.alloc.dorm_score(gj.units, dj)
                )
                if delta > EPS:
                    gi.room, gj.room = gj.room, gi.room
                    count += 1
        return count
