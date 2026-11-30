"""Scorer：統一計算共同興趣數、相同生活習慣題數、配對分數與相容性。"""
from __future__ import annotations

from itertools import combinations
from typing import Iterable

from .params import EngineParams
from .types import (
    INTEREST_CATEGORY_COUNT,
    LIFESTYLE_QUESTION_COUNT,
    PRIORITY_INTEREST,
    MatchingUnit,
)


class Scorer:
    def __init__(self, params: EngineParams):
        self.p = params
        self._cache: dict[tuple[int, int], float] = {}

    # 0～11
    @staticmethod
    def interest_score(u: MatchingUnit, v: MatchingUnit) -> int:
        return len(u.interests & v.interests)

    # 0～7
    @staticmethod
    def lifestyle_score(u: MatchingUnit, v: MatchingUnit) -> int:
        return sum(1 for a, b in zip(u.lifestyle, v.lifestyle) if a == b)

    def pair_score(self, u: MatchingUnit, v: MatchingUnit) -> float:
        """0～1。偏好相同時主要項目權重較高；偏好不同時兩項各半。"""
        key = (u.unit_id, v.unit_id) if u.unit_id < v.unit_id else (v.unit_id, u.unit_id)
        if key in self._cache:
            return self._cache[key]
        i = self.interest_score(u, v) / INTEREST_CATEGORY_COUNT
        l = self.lifestyle_score(u, v) / LIFESTYLE_QUESTION_COUNT
        if u.priority == v.priority:
            primary, secondary = (i, l) if u.priority == PRIORITY_INTEREST else (l, i)
            s = self.p.primary_weight * primary + self.p.secondary_weight * secondary
        else:
            s = self.p.cross_weight * i + (1 - self.p.cross_weight) * l
        self._cache[key] = s
        return s

    def is_compatible(self, u: MatchingUnit, v: MatchingUnit) -> bool:
        return self.interest_score(u, v) + self.lifestyle_score(u, v) > self.p.incompatible_threshold

    # ---- 房間層級 ----
    def compatible_with_all(self, u: MatchingUnit, others: Iterable[MatchingUnit]) -> bool:
        return all(self.is_compatible(u, o) for o in others)

    def avg_with(self, u: MatchingUnit, others: list[MatchingUnit]) -> float:
        if not others:
            return 0.0
        return sum(self.pair_score(u, o) for o in others) / len(others)

    def room_pairs(self, units: list[MatchingUnit]):
        """房內「不同單位」的學生兩兩配對（同隊成員共用問卷，不互相計分）。

        以人數加權：單位 u (a 人) 與 v (b 人) 之間有 a*b 組室友配對。
        """
        for u, v in combinations(units, 2):
            yield u, v, u.size * v.size

    def room_compat_sum(self, units: list[MatchingUnit]) -> float:
        return sum(self.pair_score(u, v) * w for u, v, w in self.room_pairs(units))

    def room_pair_count(self, units: list[MatchingUnit]) -> int:
        return sum(w for _, _, w in self.room_pairs(units))

    def room_incompatible_pairs(self, units: list[MatchingUnit]) -> int:
        return sum(1 for u, v, _ in self.room_pairs(units) if not self.is_compatible(u, v))
