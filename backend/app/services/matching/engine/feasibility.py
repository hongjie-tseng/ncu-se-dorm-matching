"""FeasibilityChecker：確認各房型數量足夠，不足時回報缺少的房型。

文件 C 寫「只要房間數量條件成立，演算法一定能讓每位有效申請者分到床位」，
但沒有寫出條件本身。本實作採用以下三條（男、女分開檢查）：

  B = 3、4 人隊伍數；P = 2 人隊伍數；N = 總人數
  R4、R2、R1 = 可用 4／2／1 人房數

  (1) R4 >= B                         3、4 人隊伍只能住 4 人房
  (2) 2*(R4 - B) + R2 >= P            2 人隊伍住 2 人房，或兩隊合住 4 人房
  (3) 4*R4 + 2*R2 + R1 >= N           個人申請者可住任何空床

GreedyAllocator 的處理順序（最難安排的先排、必要時強制合併 2 人隊伍、
最後以強制補位填空床）保證：條件成立 → 每個人都有床位。
"""
from __future__ import annotations

from collections import Counter

from .types import MatchingUnit, RoomSlot, Shortage


class FeasibilityChecker:
    def check(self, units: list[MatchingUnit], rooms: list[RoomSlot], gender: str) -> list[Shortage]:
        caps = Counter(r.capacity for r in rooms)
        r4, r2, r1 = caps.get(4, 0), caps.get(2, 0), caps.get(1, 0)
        big = sum(1 for u in units if u.size >= 3)
        pairs = sum(1 for u in units if u.size == 2)
        people = sum(u.size for u in units)

        shortages: list[Shortage] = []
        if r4 < big:
            shortages.append(Shortage(gender, 4, big, r4))
        elif 2 * (r4 - big) + r2 < pairs:
            # 以「可容納 2 人隊伍的名額」表示
            shortages.append(Shortage(gender, 2, pairs, 2 * (r4 - big) + r2))
        total_beds = 4 * r4 + 2 * r2 + r1
        if total_beds < people:
            shortages.append(Shortage(gender, 0, people, total_beds))
        return shortages
