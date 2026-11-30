"""媒合引擎的輸入／輸出資料結構（對應 D 文件圖 2-10 的 «dataclass»）。

引擎為純函式庫：不存取資料庫、不使用隨機數，相同輸入必得相同結果。
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from datetime import datetime
from typing import Optional

# 媒合偏好（LifestylePreference.matching_priority）
PRIORITY_INTEREST = "興趣為主"
PRIORITY_LIFESTYLE = "生活習慣為主"

INTEREST_CATEGORY_COUNT = 11   # 11 類興趣
LIFESTYLE_QUESTION_COUNT = 7   # 7 題生活習慣


@dataclass(frozen=True)
class MatchingUnit:
    """媒合單位：個人申請 = 1 人；組隊申請 = 2～4 人（共用隊長填寫的一份問卷）。"""

    unit_id: int                       # = DormApplication.application_id
    student_ids: tuple[str, ...]       # 隊長在前，其餘依學號排序
    gender: str                        # 男／女
    interests: frozenset[int]          # interest_id 集合
    lifestyle: tuple[str, ...]         # 7 題答案，順序固定
    priority: str                      # 興趣為主／生活習慣為主
    preferences: tuple[int, ...]       # 三個宿舍志願（dormitory_id，依志願序）
    submitted_at: datetime             # 只作處理順序與同分決勝，不計分

    @property
    def size(self) -> int:
        return len(self.student_ids)

    @property
    def is_team(self) -> bool:
        return self.size >= 2

    def sort_key(self) -> tuple:
        """所有「依申請時間」排序都用這個 key，確保確定性。"""
        return (self.submitted_at, self.unit_id)


@dataclass(frozen=True)
class RoomSlot:
    """一間可分配的房間（宿舍啟用 + 房間可用）。"""

    room_id: int
    dormitory_id: int
    room_number: str
    gender: str                        # 取自 Dormitory.gender_policy
    capacity: int                      # 1／2／4
    bed_ids: tuple[int, ...]           # 依 bed_number 排序

    def sort_key(self) -> tuple:
        return (self.dormitory_id, self.room_number, self.room_id)


@dataclass
class Group:
    """引擎內部用：一間房（尚未決定是哪一間）要住的媒合單位組合。"""

    capacity: int
    units: list[MatchingUnit] = field(default_factory=list)
    room: Optional[RoomSlot] = None

    @property
    def size(self) -> int:
        return sum(u.size for u in self.units)

    @property
    def vacancy(self) -> int:
        return self.capacity - self.size

    @property
    def earliest(self) -> tuple:
        return min(u.sort_key() for u in self.units)

    @property
    def has_team(self) -> bool:
        return any(u.is_team for u in self.units)


@dataclass(frozen=True)
class Assignment:
    student_id: str
    unit_id: int
    dormitory_id: int
    room_id: int
    bed_id: int


@dataclass
class QualityReport:
    """品質報告（存入 MatchingBatch.quality_report）。"""

    incompatible_rooms: int = 0        # 不相容同房數
    single_rooms_used: int = 0         # 1 人房使用數
    empty_beds: int = 0                # 已使用房間內的空床數
    unused_beds_total: int = 0         # 全部可用床位中未分配的床位數
    cross_priority_rooms: int = 0      # 跨偏好房數
    unpreferred_count: int = 0         # 非志願分配人數
    first_choice_rate: float = 0.0     # 第一志願達成率
    avg_compatibility: float = 0.0     # 平均室友相容度（0～1）
    total_students: int = 0
    rooms_used: int = 0

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class MatchingOutput:
    assignments: list[Assignment]
    report: QualityReport


@dataclass(frozen=True)
class Shortage:
    gender: str
    room_capacity: int     # 缺的房型；0 代表總床位不足
    needed: int
    available: int

    def message(self) -> str:
        kind = "總床位" if self.room_capacity == 0 else f"{self.room_capacity} 人房"
        return f"{self.gender}生 {kind}不足：需要 {self.needed}，可用 {self.available}"


class InfeasibleError(Exception):
    """可行性檢查不通過時拋出，Service 層將其記入 error_log 並把批次記為失敗。"""

    def __init__(self, shortages: list[Shortage]):
        self.shortages = shortages
        super().__init__("；".join(s.message() for s in shortages))
