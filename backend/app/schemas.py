"""Controller 層使用的 Pydantic 請求／回應模型（只做格式與欄位檢查，不含業務規則）。"""
from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------------- 1.1
class LoginIn(BaseModel):
    account: str = Field(min_length=1, max_length=50, description="學號，或職員帳號")
    password: str = Field(min_length=1, max_length=100)


# ---------------- 2.1 / 2.2
class LifestyleIn(BaseModel):
    bedtime_preference: str
    ac_usage_preference: str
    preferred_ac_temperature: str
    snoring: str
    cleaning_frequency: str
    noise_tolerance: str
    wake_up_preference: str


class ApplicationCreate(BaseModel):
    dorm_preferences: list[int] = Field(min_length=3, max_length=3, description="依志願序的 dormitory_id")
    lifestyle: LifestyleIn
    interest_ids: list[int] = Field(min_length=1)
    matching_priority: Literal["興趣為主", "生活習慣為主"]
    privacy_acknowledged: bool = Field(description="已閱讀『資料將提供室友查看』告知")


class LifestyleOut(ORM, LifestyleIn):
    matching_priority: str


class PreferenceOut(ORM):
    preference_rank: int
    dormitory_id: int
    dormitory_name: str


class InterestRef(ORM):
    interest_id: int


class ApplicationOut(ORM):
    application_id: int
    application_student_id: str
    team_application_id: Optional[int]
    academic_year: int
    submitted_at: datetime
    review_status: str
    reviewed_at: Optional[datetime]
    rejection_reason: Optional[str]
    reviewed_by_admin: Optional[str] = None
    # 衍生欄位（由 ORM 唯讀屬性提供，不是資料表欄位）
    kind: str
    team_size: int
    applicant_name: str
    department: str
    gender: str
    matching_priority: Optional[str]
    lifestyle: Optional[LifestyleOut]
    preferences: list[PreferenceOut]
    interests: list[InterestRef]


# ---------------- 3.1 / 3.2
class TeamCreate(BaseModel):
    member_student_ids: list[str] = Field(min_length=1, max_length=3)


class TeamReply(BaseModel):
    accept: bool


# ---------------- 4.3
class SatisfactionIn(BaseModel):
    satisfied: bool
    reason: Optional[str] = Field(default=None, max_length=200)


# ---------------- 5.1
class NotificationOut(ORM):
    notification_id: int
    notification_type: str
    title: str
    content: str
    link_url: Optional[str]
    is_read: bool
    created_at: datetime


# ---------------- 6.x
class DormitoryIn(BaseModel):
    dormitory_name: str = Field(max_length=10)
    gender_policy: Literal["男", "女"]
    total_floors: int = Field(ge=1)
    dormitory_status: Literal["啟用", "停用"] = "啟用"
    description: Optional[str] = Field(default=None, max_length=50)


class DormitoryPatch(BaseModel):
    dormitory_name: Optional[str] = Field(default=None, max_length=10)
    total_floors: Optional[int] = Field(default=None, ge=1)
    dormitory_status: Optional[Literal["啟用", "停用"]] = None
    description: Optional[str] = Field(default=None, max_length=50)


class DormitoryOut(ORM):
    dormitory_id: int
    dormitory_name: str
    gender_policy: str
    total_floors: int
    dormitory_status: str
    description: Optional[str]


class RoomIn(BaseModel):
    room_number: str = Field(max_length=5)
    capacity: Literal[1, 2, 4]
    room_status: Literal["可用", "維修", "停用"] = "可用"


class RoomOut(ORM):
    room_id: int
    dormitory_id: int
    room_number: str
    capacity: int
    room_status: str
    floor: Optional[int] = None          # 由房號推算
    occupied: int = 0                    # 衍生：該學年度已公布結果中，入住（未放棄）的人數


# ---------------- 7.x
class ReviewIn(BaseModel):
    approve: bool
    reason: Optional[str] = Field(default=None, max_length=100)


class FormalMatchingIn(BaseModel):
    version_id: Optional[int] = Field(default=None, description="適用本學年度的版本；不填則用最新版本")


class YearIn(BaseModel):
    academic_year: int = Field(ge=100, le=200)


class ScheduleIn(BaseModel):
    team_initiate_deadline: datetime
    team_reply_deadline: datetime
    application_open_at: datetime
    application_deadline: datetime
    allocation_confirm_deadline: datetime


class ScheduleOut(ORM, ScheduleIn):
    academic_year: int


class BatchOut(ORM):
    batch_id: int
    academic_year: int
    version_id: int
    execution_status: str
    executed_at: Optional[datetime]
    params_snapshot: dict
    quality_report: Optional[dict]
    error_log: Optional[str]
    published_at: Optional[datetime]
    published_by: Optional[str]
    # 衍生欄位（查詢時組合，不是資料表欄位）
    version_code: Optional[str] = None
    operator_id: Optional[str] = None         # 啟動者（正式批次取自操作紀錄）
    dataset_name: Optional[str] = None        # 測試批次使用的模擬資料集


class OperationLogOut(ORM):
    log_id: int
    academic_year: int
    operator_id: str
    operator_role: str
    operation_type: str
    target_type: str
    target_id: str
    result_status: str
    created_at: datetime
    operator_name: Optional[str] = None       # 學生取自 Student 表；職員帳號不存姓名


# ---------------- 8.x
class VersionIn(BaseModel):
    version_code: str = Field(max_length=20)
    target_academic_year: int
    parameters: dict


class VersionOut(ORM):
    version_id: int
    version_code: str
    parameters: dict
    target_academic_year: int
    created_by: str
    created_at: datetime
    is_locked: bool


class TestRunIn(BaseModel):
    academic_year: int
    version_id: Optional[int] = None
    dataset_id: Optional[int] = Field(default=None, description="指定模擬資料集；不填則使用該學年度核准申請")


# ---------------- 8.5 學生資料模擬
class SimulationSpecIn(BaseModel):
    seed: int = 1
    male_count: Optional[int] = Field(default=None, ge=0, description="不填則依可用床位 × fill_ratio")
    female_count: Optional[int] = Field(default=None, ge=0)
    fill_ratio: float = Field(default=0.9, gt=0, le=1)
    team_size_weights: dict[str, float] = {"1": 70, "2": 15, "3": 8, "4": 7}
    min_interests: int = Field(default=1, ge=1, le=11)
    max_interests: int = Field(default=5, ge=1, le=11)
    submit_spread_days: int = Field(default=14, ge=1)


class DatasetIn(BaseModel):
    name: str = Field(max_length=50)
    source: Literal["均勻分布", "歷年分布"] = "均勻分布"
    reference_year: Optional[int] = None
    spec: SimulationSpecIn = SimulationSpecIn()


class DatasetOut(ORM):
    dataset_id: int
    name: str
    source: str
    reference_year: Optional[int]
    generator_params: dict
    seed: int
    student_count: int
    unit_count: int
    created_by: str
    created_at: datetime
