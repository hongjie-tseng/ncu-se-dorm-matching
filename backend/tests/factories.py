"""產生測試用的合成資料（隨機只用在『產生測試資料』，引擎本身不使用隨機）。"""
from __future__ import annotations

import random
from datetime import datetime, timedelta

from app.services.matching.engine import PRIORITY_INTEREST, PRIORITY_LIFESTYLE, MatchingUnit, RoomSlot

LIFESTYLE_OPTIONS = [
    ["22點前", "22點~00點", "00點~04點", "04點後"],          # 睡眠時間
    ["長時間", "短時間"],                                   # 冷氣使用
    ["≤24°C", "25–26°C", "≥27°C"],                         # 冷氣溫度
    ["是", "否"],                                          # 打呼
    ["每天", "每週", "兩週一次", "每月"],                   # 整潔
    ["是", "否"],                                          # 噪音（可講電話）
    ["06點前", "06點~09點", "09點~12點", "12點~17點", "17點後"],  # 起床
]


def make_rooms(gender: str, dorm_ids: list[int], r4: int, r2: int, r1: int,
               start_room_id: int = 1, start_bed_id: int = 1) -> list[RoomSlot]:
    rooms, rid, bid = [], start_room_id, start_bed_id
    for d in dorm_ids:
        n = 0
        for cap, count in ((4, r4), (2, r2), (1, r1)):
            for _ in range(count):
                n += 1
                beds = tuple(range(bid, bid + cap))
                bid += cap
                rooms.append(RoomSlot(rid, d, f"{n:03d}", gender, cap, beds))
                rid += 1
    return rooms


def make_units(gender: str, dorm_ids: list[int], n_single: int, n_pair: int, n_three: int,
               n_four: int, seed: int = 42, start_unit_id: int = 1, sid_prefix: str = "S") -> list[MatchingUnit]:
    rnd = random.Random(seed)
    base = datetime(2026, 9, 1, 9, 0, 0)
    units, uid, sid = [], start_unit_id, 0
    sizes = [1] * n_single + [2] * n_pair + [3] * n_three + [4] * n_four
    rnd.shuffle(sizes)
    for size in sizes:
        ids = []
        for _ in range(size):
            sid += 1
            ids.append(f"{sid_prefix}{gender}{sid:05d}")
        units.append(MatchingUnit(
            unit_id=uid,
            student_ids=tuple(ids),
            gender=gender,
            interests=frozenset(rnd.sample(range(1, 12), rnd.randint(1, 5))),
            lifestyle=tuple(rnd.choice(opts) for opts in LIFESTYLE_OPTIONS),
            priority=rnd.choice([PRIORITY_INTEREST, PRIORITY_LIFESTYLE]),
            preferences=tuple(rnd.sample(dorm_ids, 3)),
            submitted_at=base + timedelta(minutes=rnd.randint(0, 60 * 24 * 14)),
        ))
        uid += 1
    return units
