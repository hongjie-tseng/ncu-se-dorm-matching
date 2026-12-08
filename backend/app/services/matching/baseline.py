"""隨機分配對照組（Random Baseline）：用來檢驗媒合引擎是否優於「隨機抽床位」。

不放在 engine/ 裡：媒合引擎規定不使用隨機數（文件 C）。這裡用固定種子的 random.Random，
所以同樣的輸入與種子永遠得到同樣結果，測試媒合的報告可以重現。

隨機分配和引擎一樣「先補滿 4 人房」，只有「挑人」是隨機的；只遵守硬性限制：性別、房間容量、
同隊同房，不看志願、生活習慣、興趣與媒合偏好。
  1. 依性別分開；房間依 4 人房 → 2 人房 → 1 人房的順序使用，同房型內房間順序隨機（宿舍也就隨機）。
  2. 一間補滿才換下一間：每個空位從「放得下」的剩餘學生中隨機抽一位（依人數加權＝隨機抽一位學生，
     抽到隊員就整隊入住）。
  3. 可行性保護：開新的 4 人房時，若剩下的 3／4 人隊伍數 ≥ 剩下的空 4 人房數，這間先放一支 3／4 人隊伍；
     開新的 2 人房時，2 人隊伍同理。避免 4 人房先被個人塞滿，導致大隊伍沒有房間。
  4. 品質指標與引擎完全相同（同一個 Scorer、同一份報告公式），兩者才能直接比較。
這樣兩者使用的房間數相同，差別只在「誰和誰同房、住哪一棟」。多次（不同種子）執行取平均，避免單次運氣好壞。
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


def _pick(rnd: random.Random, cands: list[MatchingUnit]) -> MatchingUnit:
    return rnd.choices(cands, weights=[u.size for u in cands])[0]   # 依人數加權＝隨機抽一位學生


def random_groups(units: list[MatchingUnit], rooms: list[RoomSlot], seed: int) -> list[Group]:
    rnd = random.Random(seed)
    by_gender: dict[str, list[MatchingUnit]] = defaultdict(list)
    for u in sorted(units, key=MatchingUnit.sort_key):
        by_gender[u.gender].append(u)
    groups: list[Group] = []
    for gender in sorted(by_gender):
        todo = by_gender[gender][:]
        rooms_g = sorted((r for r in rooms if r.gender == gender), key=RoomSlot.sort_key)
        rnd.shuffle(rooms_g)
        rooms_g.sort(key=lambda r: -r.capacity)               # 4 → 2 → 1；穩定排序，同房型內維持隨機順序
        fresh = defaultdict(int)                              # 各房型尚未使用的房間數
        for r in rooms_g:
            fresh[r.capacity] += 1
        for room in rooms_g:
            fresh[room.capacity] -= 1
            if not todo:
                break
            g = Group(capacity=room.capacity, room=room)
            # 可行性保護：大隊伍只能住 4 人房、2 人隊伍需要 2 人房或 4 人房
            if room.capacity == 4:
                big = [u for u in todo if u.size >= 3]
                if big and len(big) > fresh[4]:
                    g.units.append(_pick(rnd, big))
            elif room.capacity == 2:
                pairs = [u for u in todo if u.size == 2]
                if pairs and len(pairs) > fresh[2]:
                    g.units.append(_pick(rnd, pairs))
            for u in g.units:
                todo.remove(u)
            while True:
                fits = [u for u in todo if u.size <= g.vacancy]
                if not fits:
                    break
                u = _pick(rnd, fits)
                g.units.append(u)
                todo.remove(u)
            if g.units:
                groups.append(g)
        if todo:
            raise RandomAllocationError(f"{gender}生床位不足，無法隨機分配")
    return groups


def random_baseline(units: list[MatchingUnit], rooms: list[RoomSlot], params: EngineParams,
                    runs: int = DEFAULT_RUNS) -> dict:
    """執行 runs 次隨機分配（種子 1～runs），回傳各品質指標的平均值。"""
    scorer = Scorer(params)
    reports = [MatchingEngine._report(random_groups(units, rooms, seed), units, rooms, scorer).to_dict()
               for seed in range(1, runs + 1)]
    avg = {k: round(sum(r[k] for r in reports) / runs, 4) for k in METRICS}
    return {"runs": runs, "seeds": f"1～{runs}", **avg}
