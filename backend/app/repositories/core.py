"""Repository 層：所有 SQL 的唯一入口。不處理業務邏輯，交易由 Service 控制。"""
from __future__ import annotations

from datetime import datetime
from typing import Sequence

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, selectinload

from app.core.enums import (
    ACTIVE_REVIEW_STATUSES,
    ACTIVE_TEAM_STATUSES,
    AllocationStatus,
    BatchStatus,
    DormStatus,
    ReviewStatus,
    RoomStatus,
)
from app.models import (
    AlgorithmVersion,
    AnnualDeadline,
    Bed,
    DormApplication,
    Dormitory,
    DormPreference,
    Interest,
    MatchingBatch,
    MatchingResult,
    Notification,
    OperationLog,
    Room,
    Student,
    TeamApplication,
    TeamMember,
)


class StudentRepository:
    def __init__(self, db: Session):
        self.db = db

    def get(self, student_id: str) -> Student | None:
        return self.db.get(Student, student_id)

    def get_many(self, student_ids) -> dict[str, Student]:
        ids = list(set(student_ids))
        if not ids:
            return {}
        return {s.student_id: s for s in self.db.scalars(select(Student).where(Student.student_id.in_(ids)))}

    def lock_many(self, student_ids: Sequence[str]) -> list[Student]:
        """依學號排序後 SELECT ... FOR UPDATE，作為「每位學生的申請／組隊互斥鎖」，排序避免死結。"""
        stmt = select(Student).where(Student.student_id.in_(sorted(student_ids))) \
            .order_by(Student.student_id).with_for_update()
        return list(self.db.scalars(stmt))

    def upsert(self, **fields) -> Student:
        s = self.db.get(Student, fields["student_id"])
        if s is None:
            s = Student(**fields)
            self.db.add(s)
        else:
            for k, v in fields.items():
                setattr(s, k, v)
        return s


class DeadlineRepository:
    def __init__(self, db: Session):
        self.db = db

    def get(self, year: int) -> AnnualDeadline | None:
        return self.db.scalar(select(AnnualDeadline).where(AnnualDeadline.academic_year == year))

    def all(self) -> list[AnnualDeadline]:
        return list(self.db.scalars(select(AnnualDeadline)))

    def years(self) -> list[int]:
        return list(self.db.scalars(select(AnnualDeadline.academic_year)))


def _app_view_options():
    """API 回應需要的關聯一次載入，避免 N+1 查詢。"""
    return (selectinload(DormApplication.lifestyle),
            selectinload(DormApplication.preferences).selectinload(DormPreference.dormitory),
            selectinload(DormApplication.interests), selectinload(DormApplication.applicant),
            selectinload(DormApplication.team).selectinload(TeamApplication.members))


class ApplicationRepository:
    def __init__(self, db: Session):
        self.db = db

    def get(self, application_id: int) -> DormApplication | None:
        return self.db.scalar(
            select(DormApplication).where(DormApplication.application_id == application_id)
            .options(*_app_view_options()))

    def lock(self, application_id: int) -> DormApplication | None:
        return self.db.scalar(select(DormApplication)
                              .where(DormApplication.application_id == application_id).with_for_update())

    def find_active_by_applicant(self, student_id: str, year: int) -> DormApplication | None:
        return self.db.scalar(select(DormApplication).where(
            DormApplication.application_student_id == student_id,
            DormApplication.academic_year == year,
            DormApplication.review_status.in_(ACTIVE_REVIEW_STATUSES)))

    def find_active_by_team(self, team_id: int) -> DormApplication | None:
        return self.db.scalar(select(DormApplication).where(
            DormApplication.team_application_id == team_id,
            DormApplication.review_status.in_(ACTIVE_REVIEW_STATUSES)))

    def list_for_student(self, student_id: str, team_ids: Sequence[int], year: int) -> list[DormApplication]:
        cond = DormApplication.application_student_id == student_id
        if team_ids:
            cond = cond | DormApplication.team_application_id.in_(team_ids)
        stmt = select(DormApplication).where(cond, DormApplication.academic_year == year) \
            .order_by(DormApplication.submitted_at.desc()).options(*_app_view_options())
        return list(self.db.scalars(stmt))

    def search(self, year: int, status: str | None, kind: str | None) -> list[DormApplication]:
        stmt = select(DormApplication).where(DormApplication.academic_year == year)
        if status:
            stmt = stmt.where(DormApplication.review_status == status)
        if kind == "個人":
            stmt = stmt.where(DormApplication.team_application_id.is_(None))
        elif kind == "組隊":
            stmt = stmt.where(DormApplication.team_application_id.is_not(None))
        stmt = stmt.order_by(DormApplication.submitted_at).options(*_app_view_options())
        return list(self.db.scalars(stmt))

    def lock_pending(self, year: int) -> list[DormApplication]:
        """當學年度所有待審核申請（FOR UPDATE，避免與管理員同時審核）。"""
        return list(self.db.scalars(select(DormApplication).where(
            DormApplication.academic_year == year,
            DormApplication.review_status == ReviewStatus.PENDING.value)
            .order_by(DormApplication.submitted_at, DormApplication.application_id).with_for_update()))

    def count_pending(self, year: int) -> int:
        return self.db.scalar(select(func.count()).select_from(DormApplication).where(
            DormApplication.academic_year == year,
            DormApplication.review_status == ReviewStatus.PENDING.value)) or 0

    def list_approved(self, year: int) -> list[DormApplication]:
        stmt = select(DormApplication).where(
            DormApplication.academic_year == year,
            DormApplication.review_status == ReviewStatus.APPROVED.value).options(
            selectinload(DormApplication.lifestyle), selectinload(DormApplication.preferences),
            selectinload(DormApplication.interests),
            selectinload(DormApplication.team).selectinload(TeamApplication.members))
        return list(self.db.scalars(stmt))


class TeamRepository:
    def __init__(self, db: Session):
        self.db = db

    def get(self, team_id: int) -> TeamApplication | None:
        return self.db.get(TeamApplication, team_id)

    def lock_team(self, team_id: int) -> TeamApplication | None:
        return self.db.scalar(select(TeamApplication)
                              .where(TeamApplication.team_application_id == team_id).with_for_update())

    def find_active_team_of(self, student_id: str, year: int) -> TeamApplication | None:
        """學生作為隊長或受邀成員所屬的「待成員確認／已成立」隊伍。"""
        as_leader = select(TeamApplication.team_application_id).where(
            TeamApplication.initiator_student_id == student_id)
        as_member = select(TeamMember.team_application_id).where(TeamMember.student_id == student_id)
        return self.db.scalar(select(TeamApplication).where(
            TeamApplication.academic_year == year,
            TeamApplication.team_status.in_(ACTIVE_TEAM_STATUSES),
            TeamApplication.team_application_id.in_(as_leader.union(as_member))))

    def list_of_student(self, student_id: str, year: int) -> list[TeamApplication]:
        as_member = select(TeamMember.team_application_id).where(TeamMember.student_id == student_id)
        stmt = select(TeamApplication).where(
            TeamApplication.academic_year == year,
            (TeamApplication.initiator_student_id == student_id)
            | TeamApplication.team_application_id.in_(as_member)).options(selectinload(TeamApplication.members))
        return list(self.db.scalars(stmt))

    def list_by_status(self, year: int, status: str) -> list[TeamApplication]:
        return list(self.db.scalars(select(TeamApplication).where(
            TeamApplication.academic_year == year, TeamApplication.team_status == status)
            .options(selectinload(TeamApplication.members)).with_for_update(of=TeamApplication)))


class DormitoryRepository:
    def __init__(self, db: Session):
        self.db = db

    def get(self, dormitory_id: int) -> Dormitory | None:
        return self.db.get(Dormitory, dormitory_id)

    def list(self, gender: str | None = None, active_only: bool = False) -> list[Dormitory]:
        stmt = select(Dormitory).order_by(Dormitory.dormitory_id)
        if gender:
            stmt = stmt.where(Dormitory.gender_policy == gender)
        if active_only:
            stmt = stmt.where(Dormitory.dormitory_status == DormStatus.ACTIVE.value)
        return list(self.db.scalars(stmt))

    def count_active(self, gender: str) -> int:
        return self.db.scalar(select(func.count()).select_from(Dormitory).where(
            Dormitory.gender_policy == gender, Dormitory.dormitory_status == DormStatus.ACTIVE.value)) or 0

    def name_exists(self, name: str, exclude_id: int | None = None) -> bool:
        stmt = select(Dormitory.dormitory_id).where(Dormitory.dormitory_name == name)
        if exclude_id:
            stmt = stmt.where(Dormitory.dormitory_id != exclude_id)
        return self.db.scalar(stmt) is not None

    def room_number_exists(self, dormitory_id: int, room_number: str) -> bool:
        return self.db.scalar(select(Room.room_id).where(
            Room.dormitory_id == dormitory_id, Room.room_number == room_number)) is not None

    def get_room(self, room_id: int) -> Room | None:
        return self.db.get(Room, room_id)

    def list_rooms(self, dormitory_id: int) -> list[Room]:
        return list(self.db.scalars(select(Room).where(Room.dormitory_id == dormitory_id)
                                    .order_by(Room.room_number)))

    def available_rooms(self) -> list[Room]:
        """可媒合：宿舍啟用 + 房間可用；含床位。"""
        stmt = select(Room).join(Dormitory).where(
            Dormitory.dormitory_status == DormStatus.ACTIVE.value,
            Room.room_status == RoomStatus.AVAILABLE.value).options(
            selectinload(Room.beds), selectinload(Room.dormitory)).order_by(Room.room_id)
        return list(self.db.scalars(stmt))

    def room_occupancy(self, batch_id: int | None, dormitory_id: int | None = None,
                       room_id: int | None = None) -> dict[int, int]:
        """{room_id: 入住人數}：批次中未放棄的分配結果，依房間計數。"""
        if not batch_id:
            return {}
        stmt = select(Bed.room_id, func.count(MatchingResult.result_id))             .join(MatchingResult, MatchingResult.bed_id == Bed.bed_id)             .where(MatchingResult.batch_id == batch_id,
                   MatchingResult.allocation_status != AllocationStatus.FORFEITED.value)
        if dormitory_id:
            stmt = stmt.join(Room, Room.room_id == Bed.room_id).where(Room.dormitory_id == dormitory_id)
        if room_id:
            stmt = stmt.where(Bed.room_id == room_id)
        return dict(self.db.execute(stmt.group_by(Bed.room_id)).all())

    def bed_usage(self, batch_id: int | None):
        """各棟：總床位、已分配床位（以已公布批次中非放棄的結果計）。"""
        total = select(Dormitory.dormitory_id, Dormitory.dormitory_name, Dormitory.gender_policy,
                       Dormitory.dormitory_status, func.count(Bed.bed_id).label("total")) \
            .join(Room, Room.dormitory_id == Dormitory.dormitory_id).join(Bed, Bed.room_id == Room.room_id) \
            .where(Room.room_status == RoomStatus.AVAILABLE.value) \
            .group_by(Dormitory.dormitory_id, Dormitory.dormitory_name, Dormitory.gender_policy,
                      Dormitory.dormitory_status) \
            .order_by(Dormitory.dormitory_id)
        rows = {r.dormitory_id: {"dormitory_id": r.dormitory_id, "dormitory_name": r.dormitory_name,
                                 "gender_policy": r.gender_policy, "dormitory_status": r.dormitory_status,
                                 "total_beds": r.total, "allocated_beds": 0} for r in self.db.execute(total)}
        if batch_id:
            used = select(Room.dormitory_id, func.count(MatchingResult.result_id)) \
                .join(Bed, Bed.room_id == Room.room_id) \
                .join(MatchingResult, MatchingResult.bed_id == Bed.bed_id) \
                .where(MatchingResult.batch_id == batch_id,
                       MatchingResult.allocation_status != AllocationStatus.FORFEITED.value) \
                .group_by(Room.dormitory_id)
            for d, n in self.db.execute(used):
                if d in rows:
                    rows[d]["allocated_beds"] = n
        for r in rows.values():
            r["empty_beds"] = r["total_beds"] - r["allocated_beds"]
        return list(rows.values())


class MatchingBatchRepository:
    def __init__(self, db: Session):
        self.db = db

    def get(self, batch_id: int) -> MatchingBatch | None:
        return self.db.get(MatchingBatch, batch_id)

    def lock(self, batch_id: int) -> MatchingBatch | None:
        return self.db.scalar(select(MatchingBatch).where(MatchingBatch.batch_id == batch_id).with_for_update())

    def exists_published(self, year: int) -> bool:
        return self.published(year) is not None

    def published(self, year: int) -> MatchingBatch | None:
        return self.db.scalar(select(MatchingBatch).where(
            MatchingBatch.academic_year == year,
            MatchingBatch.execution_status == BatchStatus.PUBLISHED.value))

    def years(self) -> list[int]:
        return list(self.db.scalars(select(MatchingBatch.academic_year).distinct()))

    def in_progress(self, year: int) -> MatchingBatch | None:
        return self.db.scalar(select(MatchingBatch).where(
            MatchingBatch.academic_year == year,
            MatchingBatch.execution_status.in_([BatchStatus.QUEUED.value, BatchStatus.RUNNING.value,
                                                BatchStatus.PENDING_PUBLISH.value])))

    def create(self, batch: MatchingBatch) -> MatchingBatch:
        self.db.add(batch)
        self.db.flush()
        return batch

    def list(self, year: int | None = None) -> list[MatchingBatch]:
        stmt = select(MatchingBatch).order_by(MatchingBatch.batch_id.desc())
        if year:
            stmt = stmt.where(MatchingBatch.academic_year == year)
        return list(self.db.scalars(stmt))


class MatchingResultRepository:
    def __init__(self, db: Session):
        self.db = db

    def save_all(self, batch_id: int, rows: list[dict]) -> None:
        self.db.add_all(MatchingResult(batch_id=batch_id, allocation_status=AllocationStatus.PENDING.value, **r)
                        for r in rows)

    def of_student(self, batch_id: int, student_id: str) -> MatchingResult | None:
        return self.db.scalar(select(MatchingResult).where(
            MatchingResult.batch_id == batch_id, MatchingResult.student_id == student_id))

    def lock_result(self, batch_id: int, student_id: str) -> MatchingResult | None:
        return self.db.scalar(select(MatchingResult).where(
            MatchingResult.batch_id == batch_id, MatchingResult.student_id == student_id).with_for_update())

    def roommates(self, batch_id: int, room_id: int, exclude_student: str) -> list[MatchingResult]:
        return list(self.db.scalars(select(MatchingResult).join(Bed, Bed.bed_id == MatchingResult.bed_id).where(
            MatchingResult.batch_id == batch_id, Bed.room_id == room_id,
            MatchingResult.student_id != exclude_student)))

    def list(self, batch_id: int, dormitory_id: int | None = None, status: str | None = None):
        stmt = select(MatchingResult, Bed, Room, Dormitory, Student) \
            .join(Bed, Bed.bed_id == MatchingResult.bed_id).join(Room, Room.room_id == Bed.room_id) \
            .join(Dormitory, Dormitory.dormitory_id == Room.dormitory_id) \
            .join(Student, Student.student_id == MatchingResult.student_id) \
            .where(MatchingResult.batch_id == batch_id)
        if dormitory_id:
            stmt = stmt.where(Dormitory.dormitory_id == dormitory_id)
        if status:
            stmt = stmt.where(MatchingResult.allocation_status == status)
        return list(self.db.execute(stmt.order_by(Dormitory.dormitory_id, Room.room_number, Bed.bed_number)))

    def forfeit_pending(self, batch_id: int) -> list[str]:
        rows = self.db.execute(update(MatchingResult).where(
            MatchingResult.batch_id == batch_id,
            MatchingResult.allocation_status == AllocationStatus.PENDING.value)
            .values(allocation_status=AllocationStatus.FORFEITED.value)
            .returning(MatchingResult.student_id))
        return [r[0] for r in rows]


class AlgorithmVersionRepository:
    def __init__(self, db: Session):
        self.db = db

    def get(self, version_id: int) -> AlgorithmVersion | None:
        return self.db.get(AlgorithmVersion, version_id)

    def latest_for_year(self, year: int) -> AlgorithmVersion | None:
        return self.db.scalar(select(AlgorithmVersion).where(AlgorithmVersion.target_academic_year == year)
                              .order_by(AlgorithmVersion.created_at.desc(), AlgorithmVersion.version_id.desc())
                              .limit(1))

    def list(self) -> list[AlgorithmVersion]:
        return list(self.db.scalars(select(AlgorithmVersion).order_by(AlgorithmVersion.version_id.desc())))

    def list_for_year(self, year: int) -> list[AlgorithmVersion]:
        """適用學年度 = year 的所有版本，新的在前。"""
        return list(self.db.scalars(select(AlgorithmVersion).where(AlgorithmVersion.target_academic_year == year)
                                    .order_by(AlgorithmVersion.created_at.desc(), AlgorithmVersion.version_id.desc())))

    def add(self, v: AlgorithmVersion) -> AlgorithmVersion:
        self.db.add(v)
        self.db.flush()
        return v


class NotificationRepository:
    def __init__(self, db: Session):
        self.db = db

    def add(self, n: Notification) -> None:
        self.db.add(n)

    def exists(self, student_id: str, ntype: str, title: str, content: str) -> bool:
        return self.db.scalar(select(Notification.notification_id).where(
            Notification.student_id == student_id, Notification.notification_type == ntype,
            Notification.title == title, Notification.content == content).limit(1)) is not None

    def list_for(self, student_id: str) -> list[Notification]:
        return list(self.db.scalars(select(Notification).where(Notification.student_id == student_id)
                                    .order_by(Notification.created_at.desc())))

    def mark_read(self, student_id: str, notification_id: int) -> int:
        return self.db.execute(update(Notification).where(
            Notification.notification_id == notification_id,
            Notification.student_id == student_id).values(is_read=True)).rowcount


class OperationLogRepository:
    def __init__(self, db: Session):
        self.db = db

    def append(self, log: OperationLog) -> None:
        self.db.add(log)

    def first_operator(self, target_type: str, target_ids) -> dict[str, str]:
        """每個目標最早一筆紀錄的操作者（用來查正式批次是誰啟動的）。"""
        ids = [str(t) for t in target_ids]
        if not ids:
            return {}
        out: dict[str, str] = {}
        for log in self.db.scalars(select(OperationLog).where(
                OperationLog.target_type == target_type, OperationLog.target_id.in_(ids))
                .order_by(OperationLog.log_id)):
            out.setdefault(log.target_id, log.operator_id)
        return out

    def search(self, year: int | None, op_type: str | None, status: str | None) -> list[OperationLog]:
        stmt = select(OperationLog).order_by(OperationLog.created_at.desc())
        if year:
            stmt = stmt.where(OperationLog.academic_year == year)
        if op_type:
            stmt = stmt.where(OperationLog.operation_type == op_type)
        if status:
            stmt = stmt.where(OperationLog.result_status == status)
        return list(self.db.scalars(stmt))


class InterestRepository:
    def __init__(self, db: Session):
        self.db = db

    def all_ids(self) -> set[int]:
        return set(self.db.scalars(select(Interest.interest_id)))

    def all(self) -> list[Interest]:
        return list(self.db.scalars(select(Interest).order_by(Interest.interest_id)))


def now_utc() -> datetime:
    from datetime import timezone
    return datetime.now(timezone.utc)
