"""GreedyAllocator：依「最難安排的先排」原則分步驟安排（文件 C 步驟 3～8）。

步驟：
  3. place_big_teams   3、4 人隊伍各開一間 4 人房
  4. place_pair_teams  2 人隊伍優先與相容的另一隊合住 4 人房；
                       其餘住 2 人房；房型不夠時才強制合併（保證可行）
  5. fill_team_rooms   隊伍房的空床，挑「同偏好、與全房都相容、最相容」的個人補入
  6. group_singles     同偏好的個人以最早申請者為起點，依序挑最相容的人湊滿一間房
  7. handle_leftovers  湊不滿的人才跨偏好合併；不相容者優先分房；1 人房最後使用；
                       房間用完仍有人時，強制補入剩餘空床（可行性保證）
  8. assign_dorms      依申請時間順序，為每間房選「全房志願分數最高、且該房型還有空房」的宿舍

所有排序都使用 (submitted_at, unit_id) 或房間編號，不使用隨機數。
"""
from __future__ import annotations

from collections import Counter, defaultdict

from .params import EngineParams
from .scorer import Scorer
from .types import Group, MatchingUnit, RoomSlot


class GreedyAllocator:
    def __init__(self, scorer: Scorer, params: EngineParams):
        self.s = scorer
        self.p = params
        self.budget: Counter[int] = Counter()

    # ------------------------------------------------------------------ 入口
    def allocate(self, units: list[MatchingUnit], rooms: list[RoomSlot]) -> list[Group]:
        self.budget = Counter(r.capacity for r in rooms)
        groups: list[Group] = []
        singles = sorted((u for u in units if u.size == 1), key=MatchingUnit.sort_key)

        self.place_big_teams(units, groups)
        self.place_pair_teams(units, groups)
        self.fill_team_rooms(singles, groups)
        leftovers = self.group_singles(singles, groups)
        self.handle_leftovers(leftovers, groups)
        self.assign_dorms(groups, rooms)
        return groups

    # ------------------------------------------------------------------ 工具
    def _take(self, capacity: int) -> None:
        if self.budget[capacity] <= 0:
            raise RuntimeError(f"內部錯誤：{capacity} 人房已用完（可行性檢查應已攔下）")
        self.budget[capacity] -= 1

    def _best_single_for(self, group_units: list[MatchingUnit], candidates: list[MatchingUnit],
                         prefer_priority: str | None = None) -> MatchingUnit | None:
        """在 candidates 中挑與房內所有人都相容、平均分數最高者；同分依申請時間。"""
        best, best_key = None, None
        for c in candidates:
            if not self.s.compatible_with_all(c, group_units):
                continue
            key = (
                0 if prefer_priority is None or c.priority == prefer_priority else 1,
                -self.s.avg_with(c, group_units),
                c.sort_key(),
            )
            if best_key is None or key < best_key:
                best, best_key = c, key
        return best

    # ------------------------------------------------------------------ 步驟 3
    def place_big_teams(self, units: list[MatchingUnit], groups: list[Group]) -> None:
        for t in sorted((u for u in units if u.size >= 3), key=MatchingUnit.sort_key):
            self._take(4)
            groups.append(Group(capacity=4, units=[t]))

    # ------------------------------------------------------------------ 步驟 4
    def place_pair_teams(self, units: list[MatchingUnit], groups: list[Group]) -> None:
        pool = sorted((u for u in units if u.size == 2), key=MatchingUnit.sort_key)
        unmatched: list[MatchingUnit] = []

        # 4-1 相容的兩支 2 人隊伍合住 4 人房（同偏好優先、分數高優先、申請早優先）
        while pool:
            p = pool.pop(0)
            if self.budget[4] <= 0:
                unmatched.append(p)
                continue
            q = self._best_single_for([p], pool, prefer_priority=p.priority)
            if q is None:
                unmatched.append(p)
                continue
            pool.remove(q)
            self._take(4)
            groups.append(Group(capacity=4, units=[p, q]))

        # 4-2 房型不夠時，強制合併（不相容也合併）以保證每支隊伍都有房
        unmatched.sort(key=MatchingUnit.sort_key)
        while len(unmatched) > self.budget[2] + self.budget[4] and len(unmatched) >= 2 and self.budget[4] > 0:
            p = unmatched.pop(0)
            q = min(unmatched, key=lambda c: (-self.s.pair_score(p, c), c.sort_key()))
            unmatched.remove(q)
            self._take(4)
            groups.append(Group(capacity=4, units=[p, q]))

        # 4-3 其餘 2 人隊伍：先住 2 人房（剛好住滿），不夠再住 4 人房（之後由個人補滿）
        for p in unmatched:
            cap = 2 if self.budget[2] > 0 else 4
            self._take(cap)
            groups.append(Group(capacity=cap, units=[p]))

    # ------------------------------------------------------------------ 步驟 5
    def fill_team_rooms(self, singles: list[MatchingUnit], groups: list[Group]) -> None:
        for g in sorted((g for g in groups if g.vacancy > 0), key=lambda g: g.earliest):
            team_priorities = {u.priority for u in g.units}
            while g.vacancy > 0:
                cands = [s for s in singles if s.priority in team_priorities]
                best = self._best_single_for(g.units, cands)
                if best is None:
                    break
                singles.remove(best)
                g.units.append(best)

    # ------------------------------------------------------------------ 步驟 6
    def group_singles(self, singles: list[MatchingUnit], groups: list[Group]) -> list[MatchingUnit]:
        """回傳湊不滿房間的人（交給步驟 7）。"""
        pool = list(singles)               # 已依申請時間排序
        leftovers: list[MatchingUnit] = []
        while pool:
            seed = pool.pop(0)
            target = 4 if self.budget[4] > 0 else (2 if self.budget[2] > 0 else 0)
            if target == 0:                # 只剩 1 人房 → 留到最後
                leftovers.append(seed)
                continue
            members = [seed]
            while len(members) < target:
                same = [c for c in pool if c.priority == seed.priority]
                best = self._best_single_for(members, same)
                if best is None:
                    break
                pool.remove(best)
                members.append(best)
            if len(members) == target:
                self._take(target)
                groups.append(Group(capacity=target, units=members))
            else:
                leftovers.extend(members)
        leftovers.sort(key=MatchingUnit.sort_key)
        return leftovers

    # ------------------------------------------------------------------ 步驟 7
    def handle_leftovers(self, leftovers: list[MatchingUnit], groups: list[Group]) -> None:
        # 7-1 先補進既有房間的空床（必須與全房相容，可跨偏好，同偏好優先）
        unplaced: list[MatchingUnit] = []
        for s in leftovers:
            best_g, best_key = None, None
            for g in groups:
                if g.vacancy <= 0 or not self.s.compatible_with_all(s, g.units):
                    continue
                same = any(u.priority == s.priority for u in g.units)
                key = (0 if same else 1, -self.s.avg_with(s, g.units), g.earliest)
                if best_key is None or key < best_key:
                    best_g, best_key = g, key
            if best_g is not None:
                best_g.units.append(s)
            else:
                unplaced.append(s)

        # 7-2 新開房間：4 人房 → 2 人房 → 1 人房（1 人房最後使用）；不相容者不同房
        pool = unplaced
        while pool and any(self.budget[c] > 0 for c in (4, 2, 1)):
            seed = pool.pop(0)
            cap = 4 if self.budget[4] > 0 else (2 if self.budget[2] > 0 else 1)
            self._take(cap)
            g = Group(capacity=cap, units=[seed])
            while g.vacancy > 0:
                best = self._best_single_for(g.units, pool, prefer_priority=seed.priority)
                if best is None:
                    break
                pool.remove(best)
                g.units.append(best)
            groups.append(g)

        # 7-3 房間已全部開出仍有人：強制補入空床（相容度最高、不相容對數最少者優先）
        for s in pool:
            cands = [g for g in groups if g.vacancy > 0]
            if not cands:
                raise RuntimeError("內部錯誤：沒有空床（可行性檢查應已攔下）")
            g = min(
                cands,
                key=lambda g: (
                    sum(1 for u in g.units if not self.s.is_compatible(s, u)),
                    -self.s.avg_with(s, g.units),
                    g.earliest,
                ),
            )
            g.units.append(s)

    # ------------------------------------------------------------------ 步驟 8
    def assign_dorms(self, groups: list[Group], rooms: list[RoomSlot]) -> None:
        free: dict[tuple[int, int], list[RoomSlot]] = defaultdict(list)
        for r in sorted(rooms, key=RoomSlot.sort_key):
            free[(r.dormitory_id, r.capacity)].append(r)

        for g in sorted(groups, key=lambda g: g.earliest):
            dorms = sorted({d for (d, cap), lst in free.items() if cap == g.capacity and lst})
            if not dorms:
                raise RuntimeError(f"內部錯誤：沒有可用的 {g.capacity} 人房")
            best = max(dorms, key=lambda d: (self.dorm_score(g.units, d), -d))
            g.room = free[(best, g.capacity)].pop(0)

    def dorm_score(self, units: list[MatchingUnit], dormitory_id: int) -> float:
        total = 0.0
        for u in units:
            rank = u.preferences.index(dormitory_id) + 1 if dormitory_id in u.preferences else None
            total += self.p.pref_score(rank) * u.size
        return total
