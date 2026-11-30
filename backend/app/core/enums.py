"""所有狀態值集中定義（文件 A「選項統一定義」）。值沿用文件 B 資料表的中文列舉。"""
from enum import Enum


class Role(str, Enum):
    STUDENT = "學生"
    ADMIN = "宿舍管理員"
    DEVELOPER = "開發者"
    SYSTEM = "系統"


class Gender(str, Enum):
    MALE = "男"
    FEMALE = "女"


class EnrollmentStatus(str, Enum):
    ENROLLED = "在學"
    GRADUATED = "畢業"
    SUSPENDED = "休學"


class ReviewStatus(str, Enum):
    PENDING = "待審核"
    APPROVED = "核准"
    REJECTED = "駁回"


ACTIVE_REVIEW_STATUSES = (ReviewStatus.PENDING.value, ReviewStatus.APPROVED.value)


class TeamStatus(str, Enum):
    PENDING = "待成員確認"
    FORMED = "已成立"
    CANCELLED = "已取消"


ACTIVE_TEAM_STATUSES = (TeamStatus.PENDING.value, TeamStatus.FORMED.value)


class MemberDecision(str, Enum):
    PENDING = "待確認"
    ACCEPT = "同意"
    REJECT = "不同意"


class DormStatus(str, Enum):
    ACTIVE = "啟用"
    INACTIVE = "停用"


class RoomStatus(str, Enum):
    AVAILABLE = "可用"
    MAINTENANCE = "維修"
    DISABLED = "停用"


class BatchStatus(str, Enum):
    QUEUED = "待執行"
    RUNNING = "執行中"
    PENDING_PUBLISH = "待公布"
    PUBLISHED = "已公布"
    VOIDED = "已作廢"
    FAILED = "失敗"


class AllocationStatus(str, Enum):
    PENDING = "待確認"
    CONFIRMED = "已確認"
    FORFEITED = "已放棄"


class Satisfaction(str, Enum):
    SATISFIED = "滿意"
    UNSATISFIED = "不滿意"


class MatchingPriority(str, Enum):
    INTEREST = "興趣為主"
    LIFESTYLE = "生活習慣為主"


class OperationType(str, Enum):
    TEAM_STATUS = "組隊狀態變更"
    REVIEW = "申請審核"
    MATCHING = "正式媒合"
    ALLOCATION = "床位確認與放棄"
    SCHEDULE = "期程設定"


class MatchingMode(str, Enum):
    FORMAL = "formal"
    TEST = "test"


# ---- 生活習慣 7 題的固定選項（前端下拉選單與後端驗證共用）----
LIFESTYLE_OPTIONS: dict[str, tuple[str, ...]] = {
    "bedtime_preference": ("22點前", "22點~00點", "00點~04點", "04點後"),
    "ac_usage_preference": ("長時間", "短時間"),
    "preferred_ac_temperature": ("≤24°C", "25–26°C", "≥27°C"),
    "snoring": ("是", "否"),
    "cleaning_frequency": ("每天", "每週", "兩週一次", "每月"),
    "noise_tolerance": ("是", "否"),
    "wake_up_preference": ("06點前", "06點~09點", "09點~12點", "12點~17點", "17點後"),
}
LIFESTYLE_FIELDS = tuple(LIFESTYLE_OPTIONS)   # 引擎比對時的固定順序
