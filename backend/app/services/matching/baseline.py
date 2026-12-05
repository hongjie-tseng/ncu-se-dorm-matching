"""隨機分配對照組（Random Baseline）：用來檢驗媒合引擎是否優於「隨機抽床位」。

不放在 engine/ 裡：媒合引擎規定不使用隨機數（文件 C）。這裡用固定種子的 random.Random，
所以同樣的輸入與種子永遠得到同樣結果，測試媒合的報告可以重現。

隨機分配只遵守硬性限制：性別、房間容量、同隊同房；不看志願、生活習慣、興趣與媒合偏好。
  1. 依性別分開；隊伍先排（4 → 3 → 2 人，同人數內隨機順序），個人最後。
  2. 每個單位在「剩餘床位 ≥ 單位人數」的房間中隨機挑一間（宿舍與房間都是隨機的）。
     個人依剩餘床位數加權，等同隨機抽一張空床。
  3. 品質指標與引擎完全相同（同一個 Scorer、同一份報告公式），兩者才能直接比較。
多次（不同種子）執行取平均，避免單次運氣好壞。
"""
from __future__ import annotations

import random
from collections import defaultdict

from app.services.matching.engine import EngineParams, MatchingEngine, MatchingUnit, RoomSlot, Scorer
from app.services.matching.engine.types import Group

DEFAULT_RUNS = 20
METRICS = ("first_choice_rate", "avg_compatibility", "incompatible_rooms", "unpreferred_count",
           "cross_priority_rooms", "rooms_used", "empty_beds")


class RandomAllocationError(Exception):
    pass


def random_groups(units: list[MatchingUnit], rooms: list[RoomSlot], seed: int) -> list[Group]:
    rnd = random.Random(seed)
    by_gender: dict[str, list[MatchingUnit]] = defaultdict(list)
    for u in sorted(units, key=MatchingUnit.sort_key):
        by_gender[u.gender].append(u)
    groups: list[Group] = []
    for gender in sorted(by_gender):
        rooms_g = sorted((r for r in rooms if r.gender == gender), key=RoomSlot.sort_key)
        open_groups: dict[int, Group] = {r.room_id: Group(capacity=r.capacity, room=r) for r in rooms_g}
        todo = by_gender[gender][:]
        rnd.shuffle(todo)
        todo.sort(key=lambda u: -u.size)                      # 穩定排序：同人數內維持隨機順序
        for u in todo:
            cands = [g for g in open_groups.values() if g.vacancy >= u.size]
            if not cands:
                raise RandomAllocationError(f"{gender}生床位不足，無法隨機分配")
            weights = [g.vacancy for g in cands] if u.size == 1 else None
            rnd.choices(cands, weights=weights)[0].units.append(u)
        groups += [g for g in open_groups.values() if g.units]
    return groups


def random_baseline(units: list[MatchingUnit], rooms: list[RoomSlot], params: EngineParams,
                    runs: int = DEFAULT_RUNS) -> dict:
    """執行 runs 次隨機分配（種子 1～runs），回傳各品質指標的平均值。"""
    scorer = Scorer(params)
    reports = [MatchingEngine._report(random_groups(units, rooms, seed), units, rooms, scorer).to_dict()
               for seed in range(1, runs + 1)]
    avg = {k: round(sum(r[k] for r in reports) / runs, 4) for k in METRICS}
    return {"runs": runs, "seeds": f"1～{runs}", **avg}
