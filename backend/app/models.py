"""ORM 實體：文件 B「實體關聯圖」的 15 個一般實體 + 2 個關聯實體。

欄位名稱、型態與唯一性限制皆對應文件 B；部分唯一索引以 postgresql_where 宣告。
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import MATCH_SCHEMA, Base

# ------------------------------------------------------------------ 申請與組隊


class Student(Base):
    __tablename__ = "student"
    student_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    full_name: Mapped[str] = mapped_column(String(50))
    department: Mapped[str] = mapped_column(String(20))
    current_year_level: Mapped[str] = mapped_column(String(5))
    email: Mapped[str] = mapped_column(String(50), unique=True)
    gender: Mapped[str] = mapped_column(String(5))
    enrollment_status: Mapped[str] = mapped_column(String(5))
    admission_academic_year: Mapped[int] = mapped_column(Integer)


class TeamApplication(Base):
    __tablename__ = "team_application"
    team_application_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    academic_year: Mapped[int] = mapped_column(Integer)
    initiator_student_id: Mapped[str] = mapped_column(ForeignKey("student.student_id"))
    team_status: Mapped[str] = mapped_column(String(10))
    team_submitted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    members: Mapped[list["TeamMember"]] = relationship(back_populates="team", order_by="TeamMember.student_id")

    __table_args__ = (
        Index(
            "uq_team_active_initiator", "academic_year", "initiator_student_id", unique=True,
            postgresql_where=text("team_status IN ('待成員確認','已成立')"),
        ),
    )


class TeamMember(Base):
    """只記受邀成員（1～3 筆）；隊長記於 TeamApplication.initiator_student_id。"""
    __tablename__ = "team_member"
    team_application_id: Mapped[int] = mapped_column(
        ForeignKey("team_application.team_application_id"), primary_key=True)
    student_id: Mapped[str] = mapped_column(ForeignKey("student.student_id"), primary_key=True)
    participation_decision: Mapped[str] = mapped_column(String(10))
    response_time: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    team: Mapped[TeamApplication] = relationship(back_populates="members")


class DormApplication(Base):
    __tablename__ = "dorm_application"
    application_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    application_student_id: Mapped[str] = mapped_column(ForeignKey("student.student_id"))
    team_application_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("team_application.team_application_id"))
    academic_year: Mapped[int] = mapped_column(Integer)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    review_status: Mapped[str] = mapped_column(String(10))
    reviewed_by_admin: Mapped[Optional[str]] = mapped_column(String(50))
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    rejection_reason: Mapped[Optional[str]] = mapped_column(String(100))

    lifestyle: Mapped["LifestylePreference"] = relationship(uselist=False, back_populates="application")
    preferences: Mapped[list["DormPreference"]] = relationship(order_by="DormPreference.preference_rank")
    interests: Mapped[list["DormInterest"]] = relationship()
    team: Mapped[Optional[TeamApplication]] = relationship()
    applicant: Mapped[Student] = relationship()

    # ---- 以下為唯讀的衍生屬性（不對應資料表欄位），供 API 回應使用
    @property
    def kind(self) -> str:
        return "組隊" if self.team_application_id else "個人"

    @property
    def team_size(self) -> int:
        return 1 + len(self.team.members) if self.team else 1

    @property
    def applicant_name(self) -> str:
        return self.applicant.full_name

    @property
    def department(self) -> str:
        return self.applicant.department

    @property
    def gender(self) -> str:
        return self.applicant.gender

    @property
    def matching_priority(self) -> Optional[str]:
        return self.lifestyle.matching_priority if self.lifestyle else None

    __table_args__ = (
        Index(
            "uq_application_active", "application_student_id", "academic_year", unique=True,
            postgresql_where=text("review_status IN ('待審核','核准')"),
        ),
    )


# ------------------------------------------------------------------ 偏好調查


class LifestylePreference(Base):
    __tablename__ = "lifestyle_preference"
    questionnaire_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("dorm_application.application_id"), unique=True)
    bedtime_preference: Mapped[str] = mapped_column(String(10))
    ac_usage_preference: Mapped[str] = mapped_column(String(10))
    preferred_ac_temperature: Mapped[str] = mapped_column(String(10))  # 文件寫 VARCHAR(5)，「25–26°C」需 7 字元，建議放寬
    snoring: Mapped[str] = mapped_column(String(5))
    cleaning_frequency: Mapped[str] = mapped_column(String(10))
    noise_tolerance: Mapped[str] = mapped_column(String(5))
    wake_up_preference: Mapped[str] = mapped_column(String(10))
    matching_priority: Mapped[str] = mapped_column(String(10))

    application: Mapped[DormApplication] = relationship(back_populates="lifestyle")


class Interest(Base):
    __tablename__ = "interest"
    interest_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    interest_name: Mapped[str] = mapped_column(String(50))


class DormInterest(Base):
    __tablename__ = "dorm_interest"
    interest_id: Mapped[int] = mapped_column(ForeignKey("interest.interest_id"), primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("dorm_application.application_id"), primary_key=True)


class DormPreference(Base):
    __tablename__ = "dorm_preference"
    application_id: Mapped[int] = mapped_column(ForeignKey("dorm_application.application_id"), primary_key=True)
    preference_rank: Mapped[int] = mapped_column(Integer, primary_key=True)
    dormitory_id: Mapped[int] = mapped_column(ForeignKey("dormitory.dormitory_id"))
    dormitory: Mapped["Dormitory"] = relationship()

    @property
    def dormitory_name(self) -> str:          # 唯讀衍生屬性
        return self.dormitory.dormitory_name

    __table_args__ = (
        UniqueConstraint("application_id", "dormitory_id"),
        CheckConstraint("preference_rank BETWEEN 1 AND 3"),
    )


# ------------------------------------------------------------------ 宿舍資源


class Dormitory(Base):
    __tablename__ = "dormitory"
    dormitory_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    dormitory_name: Mapped[str] = mapped_column(String(10), unique=True)
    gender_policy: Mapped[str] = mapped_column(String(5))
    total_floors: Mapped[int] = mapped_column(Integer)
    dormitory_status: Mapped[str] = mapped_column(String(5))
    description: Mapped[Optional[str]] = mapped_column(String(50))

    rooms: Mapped[list["Room"]] = relationship(back_populates="dormitory", order_by="Room.room_number")


class Room(Base):
    __tablename__ = "room"
    room_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    dormitory_id: Mapped[int] = mapped_column(ForeignKey("dormitory.dormitory_id"))
    room_number: Mapped[str] = mapped_column(String(5))
    capacity: Mapped[int] = mapped_column(Integer)
    room_status: Mapped[str] = mapped_column(String(5))

    dormitory: Mapped[Dormitory] = relationship(back_populates="rooms")
    beds: Mapped[list["Bed"]] = relationship(back_populates="room", order_by="Bed.bed_number")

    @property
    def floor(self) -> Optional[int]:
        """唯讀衍生屬性：房號為「樓層＋兩碼」（如 305）時推算樓層，其他格式回傳 None。"""
        n = self.room_number
        return int(n[:-2]) if n.isdigit() and len(n) >= 3 else None

    __table_args__ = (
        UniqueConstraint("dormitory_id", "room_number"),
        CheckConstraint("capacity IN (1, 2, 4)"),
    )


class Bed(Base):
    __tablename__ = "bed"
    bed_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("room.room_id"))
    bed_number: Mapped[int] = mapped_column(Integer)
    room: Mapped[Room] = relationship(back_populates="beds")
    __table_args__ = (UniqueConstraint("room_id", "bed_number"),)


# ------------------------------------------------------------------ 媒合與結果


class AlgorithmVersion(Base):
    __tablename__ = "algorithm_version"
    version_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    version_code: Mapped[str] = mapped_column(String(20), unique=True)
    parameters: Mapped[dict] = mapped_column(JSON)
    target_academic_year: Mapped[int] = mapped_column(Integer)
    created_by: Mapped[str] = mapped_column(String(50))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    is_locked: Mapped[bool] = mapped_column(Boolean, default=False)


class MatchingBatch(Base):
    """正式 → public.matching_batch；測試 → sim.matching_batch（schema_translate_map）。"""
    __tablename__ = "matching_batch"
    batch_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    academic_year: Mapped[int] = mapped_column(Integer)
    version_id: Mapped[int] = mapped_column(ForeignKey("algorithm_version.version_id"))
    params_snapshot: Mapped[dict] = mapped_column(JSON)
    execution_status: Mapped[str] = mapped_column(String(10))
    executed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    quality_report: Mapped[Optional[dict]] = mapped_column(JSON)
    error_log: Mapped[Optional[str]] = mapped_column(Text)
    published_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    published_by: Mapped[Optional[str]] = mapped_column(String(50))

    __table_args__ = (
        Index("uq_batch_published", "academic_year", unique=True,
              postgresql_where=text("execution_status = '已公布'")),
        # 【補充】文件未列：同學年度同時只能有一個「執行中／待公布」批次，防止重複啟動
        Index("uq_batch_in_progress", "academic_year", unique=True,
              postgresql_where=text("execution_status IN ('待執行','執行中','待公布')")),
        {"schema": MATCH_SCHEMA},
    )


class MatchingResult(Base):
    __tablename__ = "matching_result"
    result_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey(f"{MATCH_SCHEMA}.matching_batch.batch_id"))
    student_id: Mapped[str] = mapped_column(ForeignKey("student.student_id"))
    bed_id: Mapped[int] = mapped_column(ForeignKey("bed.bed_id"))
    allocation_status: Mapped[str] = mapped_column(String(10))
    satisfaction: Mapped[Optional[str]] = mapped_column(String(5))
    dissatisfaction_reason: Mapped[Optional[str]] = mapped_column(String(200))

    __table_args__ = (
        UniqueConstraint("batch_id", "student_id"),
        UniqueConstraint("batch_id", "bed_id"),
        {"schema": MATCH_SCHEMA},
    )


class AnnualDeadline(Base):
    __tablename__ = "annual_deadline"
    deadline_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    academic_year: Mapped[int] = mapped_column(Integer, unique=True)
    team_initiate_deadline: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    team_reply_deadline: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    application_open_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    application_deadline: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    allocation_confirm_deadline: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        CheckConstraint("team_initiate_deadline < team_reply_deadline"),
        CheckConstraint("team_reply_deadline < application_deadline"),
        CheckConstraint("application_open_at < application_deadline"),
    )


class SimDataset(Base):
    """【新增】學生資料模擬產生的資料集，固定存在 sim schema，與正式資料隔離。

    units 為媒合單位的 JSON（含模擬學號、性別、問卷、志願、申請時間），測試媒合時直接載入。
    """
    __tablename__ = "sim_dataset"
    dataset_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(50))
    source: Mapped[str] = mapped_column(String(10))                 # 均勻分布／歷年分布
    reference_year: Mapped[Optional[int]] = mapped_column(Integer)  # 歷年分布的參考學年度
    generator_params: Mapped[dict] = mapped_column(JSON)            # SimulationSpec
    seed: Mapped[int] = mapped_column(Integer)
    student_count: Mapped[int] = mapped_column(Integer)
    unit_count: Mapped[int] = mapped_column(Integer)
    units: Mapped[list] = mapped_column(JSON)
    created_by: Mapped[str] = mapped_column(String(50))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = {"schema": "sim"}


# ------------------------------------------------------------------ 系統紀錄


class OperationLog(Base):
    """只可新增：應用程式不提供 update/delete，資料庫端另以 trigger 擋（見 scripts/init_db.py）。"""
    __tablename__ = "operation_log"
    log_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    academic_year: Mapped[int] = mapped_column(Integer)
    operator_id: Mapped[str] = mapped_column(String(50))
    operator_role: Mapped[str] = mapped_column(String(10))
    operation_type: Mapped[str] = mapped_column(String(20))
    target_type: Mapped[str] = mapped_column(String(20))
    target_id: Mapped[str] = mapped_column(String(20))
    result_status: Mapped[str] = mapped_column(String(10))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (Index("ix_oplog_query", "academic_year", "operation_type", "result_status"),)


class Notification(Base):
    __tablename__ = "notification"
    notification_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    student_id: Mapped[str] = mapped_column(ForeignKey("student.student_id"))
    notification_type: Mapped[str] = mapped_column(String(20))
    title: Mapped[str] = mapped_column(String(50))
    content: Mapped[str] = mapped_column(String(200))
    link_url: Mapped[Optional[str]] = mapped_column(String(100))
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (Index("ix_notification_student", "student_id", "created_at"),)
