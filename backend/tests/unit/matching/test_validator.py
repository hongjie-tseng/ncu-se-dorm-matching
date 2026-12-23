"""結果驗證器：硬性限制逐條測試（每條各有一個違規案例，另含一個完全合法的案例）。"""
from datetime import datetime

import pytest

from app.services.matching.engine import Assignment, MatchingUnit, RoomSlot
from app.services.matching.engine.types import PRIORITY_INTEREST
from app.services.matching.validator import ResultValidator


def unit(uid, students, gender="男"):
    return MatchingUnit(uid, students, gender, frozenset({1}), ("a",) * 7, PRIORITY_INTEREST,
                        (1, 2, 3), datetime(2026, 9, 1))


UNITS = [unit(1, ("T1", "T2")), unit(2, ("S1",))]
ROOMS = [RoomSlot(1, 1, "101", "男", 2, (1, 2)), RoomSlot(2, 1, "102", "男", 2, (3, 4)),
         RoomSlot(3, 2, "201", "女", 1, (5,))]
GOOD = [Assignment("T1", 1, 1, 1, 1), Assignment("T2", 1, 1, 1, 2), Assignment("S1", 2, 1, 2, 3)]


def rules(assignments, units=UNITS, rooms=ROOMS):
    return {v.rule for v in ResultValidator().validate(assignments, units, rooms)}


def test_valid_result_has_no_violation():
    assert rules(GOOD) == set()


@pytest.mark.parametrize("rule, assignments", [
    ("僅核准申請", GOOD + [Assignment("X9", 9, 1, 2, 4)]),
    ("每人一床", GOOD + [Assignment("S1", 2, 1, 2, 4)]),
    ("每人一床", GOOD[:2]),                                                   # 核准的人沒有床位
    ("每床一人", GOOD[:2] + [Assignment("S1", 2, 1, 1, 2)]),
    ("房內組合合法", GOOD[:2] + [Assignment("S1", 2, 1, 2, 1)]),              # 床位不屬於該房
    ("房內組合合法", GOOD[:2] + [Assignment("S1", 2, 1, 99, 3)]),             # 房間不可用
    ("房內組合合法", GOOD[:2] + [Assignment("S1", 2, 9, 2, 3)]),              # 房間不屬於該宿舍
    ("性別相符", GOOD[:2] + [Assignment("S1", 2, 2, 3, 5)]),
    ("不超容量", GOOD + [Assignment("X9", 9, 1, 1, 9)]),
    ("隊伍同房", [GOOD[0], Assignment("T2", 1, 1, 2, 4), GOOD[2]]),
], ids=["未核准者", "一人兩床", "漏分配", "一床兩人", "床位錯置", "房間不可用", "宿舍不符", "性別不符", "超過容量", "隊伍拆散"])
def test_each_hard_constraint_is_detected(rule, assignments):
    assert rule in rules(assignments)
