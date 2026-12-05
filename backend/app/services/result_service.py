"""[4.1, 4.2, 4.3] 媒合結果：查詢（室友 DTO）、確認／放棄、滿意度。期限檢查由呼叫端負責。"""
from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.core.enums import LIFESTYLE_FIELDS, AllocationStatus, OperationType, Role, Satisfaction
from app.core.errors import BusinessError, Conflict, Forbidden, NotFound
from app.models import Bed, DormApplication, MatchingBatch, MatchingResult, Student
from app.repositories.core import (
    ApplicationRepository,
    InterestRepository,
    MatchingBatchRepository,
    MatchingResultRepository,
    TeamRepository,
)
from app.services.common import SYSTEM_OPERATOR, OperationLogService


@dataclass
class RoommateProfileDTO:
    """室友 DTO：姓名、系所、年級、床號，以及指定的生活習慣與興趣；不含帳號（學號）與完整申請資料。"""
    display_name: str                       # 姓名
    department: str
    year_level: str
    bed_number: int
    lifestyle: dict
    interests: list[str]
    filled_by_leader: bool
    same_team: bool = False                 # 與我同一支隊伍（組隊申請者）


class ResultService:
    def __init__(self, db: Session):
        self.db = db
        self.batches = MatchingBatchRepository(db)
        self.results = MatchingResultRepository(db)
        self.apps = ApplicationRepository(db)
        self.teams = TeamRepository(db)
        self.interests = InterestRepository(db)
        self.oplog = OperationLogService(db)

    def published_batch(self, year: int) -> MatchingBatch:
        b = self.batches.published(year)
        if b is None:
            raise NotFound("NOT_PUBLISHED", "本學年度分配結果尚未公布")
        return b

    def _application_of(self, student_id: str, year: int) -> DormApplication | None:
        app = self.apps.find_active_by_applicant(student_id, year)
        if app:
            return app
        for t in self.teams.list_of_student(student_id, year):
            app = self.apps.find_active_by_team(t.team_application_id)
            if app:
                return app
        return None

    def roommate_profile(self, student_id: str, year: int, bed_number: int,
                         my_app_id: int | None = None) -> RoommateProfileDTO:
        app = self._application_of(student_id, year)
        app = self.apps.get(app.application_id) if app else None
        names = {i.interest_id: i.interest_name for i in self.interests.all()}
        s = self.db.get(Student, student_id)
        return RoommateProfileDTO(
            display_name=s.full_name if s else "室友", department=s.department if s else "",
            year_level=s.current_year_level if s else "", bed_number=bed_number,
            lifestyle={f: getattr(app.lifestyle, f) for f in LIFESTYLE_FIELDS} if app else {},
            interests=sorted(names[i.interest_id] for i in app.interests) if app else [],
            filled_by_leader=bool(app and app.team_application_id),
            same_team=bool(app and my_app_id and app.application_id == my_app_id and app.team_application_id),
        )

    # ------------------------------------------------------------ 4.1
    def result_of(self, student_id: str, year: int, confirm_closed: bool = False) -> dict:
        """confirm_closed：床位確認期限已過。逾期仍「待確認」者在畫面上直接視為已放棄
        （排程掃描會在數分鐘內正式寫入），也不能再填滿意度。"""
        batch = self.published_batch(year)
        r = self.results.of_student(batch.batch_id, student_id)
        if r is None:
            raise NotFound("NO_ALLOCATION", "您在本學年度沒有分配結果")
        bed: Bed = self.db.get(Bed, r.bed_id)
        room = bed.room
        mates = self.results.roommates(batch.batch_id, room.room_id, student_id)
        mine = self._application_of(student_id, year)
        mine = self.apps.get(mine.application_id) if mine else None
        rank = next((p.preference_rank for p in mine.preferences if p.dormitory_id == room.dormitory_id), None) \
            if mine else None
        names = {i.interest_id: i.interest_name for i in self.interests.all()}
        expired = confirm_closed and r.allocation_status == AllocationStatus.PENDING.value
        status = AllocationStatus.FORFEITED.value if expired else r.allocation_status
        return {
            "dormitory_id": room.dormitory_id,
            "dormitory_name": room.dormitory.dormitory_name, "room_number": room.room_number,
            "capacity": room.capacity, "bed_number": bed.bed_number, "allocation_status": status,
            "expired": expired,                                             # 逾期未確認（視為放棄）
            # 已確認或已放棄、且在床位確認期限內，都可以填滿意度
            "can_rate": not confirm_closed and r.allocation_status in (AllocationStatus.CONFIRMED.value,
                                                                       AllocationStatus.FORFEITED.value),
            "satisfaction": r.satisfaction, "dissatisfaction_reason": r.dissatisfaction_reason,
            "preference_rank": rank,                                        # None = 非志願
            "my_interests": sorted(names[i.interest_id] for i in mine.interests) if mine else [],
            "roommates": [self.roommate_profile(m.student_id, year, self.db.get(Bed, m.bed_id).bed_number,
                                                mine.application_id if mine else None).__dict__
                          for m in sorted(mates, key=lambda m: self.db.get(Bed, m.bed_id).bed_number)],
        }

    # ------------------------------------------------------------ 4.2
    def change_status(self, student_id: str, year: int, target: AllocationStatus) -> MatchingResult:
        batch = self.published_batch(year)
        r = self.results.lock_result(batch.batch_id, student_id)
        if r is None:
            raise NotFound("NO_ALLOCATION", "您在本學年度沒有分配結果")
        if r.allocation_status != AllocationStatus.PENDING.value:
            raise Conflict("ALREADY_DECIDED", f"您已「{r.allocation_status}」，不可再變更")
        r.allocation_status = target.value          # 放棄只影響自己；空床不再分配
        self.oplog.record(year=year, operator_id=student_id, operator_role=Role.STUDENT.value,
                          op_type=OperationType.ALLOCATION, target_type="MatchingResult", target_id=r.result_id)
        return r

    # ------------------------------------------------------------ 4.3
    def submit_satisfaction(self, student_id: str, year: int, satisfied: bool, reason: str | None) -> MatchingResult:
        batch = self.published_batch(year)
        r = self.results.lock_result(batch.batch_id, student_id)
        if r is None or r.allocation_status not in (AllocationStatus.CONFIRMED.value, AllocationStatus.FORFEITED.value):
            raise Forbidden("NOT_DECIDED", "請先確認或放棄床位，再填寫滿意度")
        if not satisfied and not (reason and reason.strip()):
            raise BusinessError("REASON_REQUIRED", "選擇不滿意時須填寫原因")
        r.satisfaction = (Satisfaction.SATISFIED if satisfied else Satisfaction.UNSATISFIED).value
        r.dissatisfaction_reason = None if satisfied else reason.strip()[:200]
        return r

    # ------------------------------------------------------------ 逾期處理
    def forfeit_all_pending(self, year: int) -> list[str]:
        batch = self.batches.published(year)
        if batch is None:
            return []
        ids = self.results.forfeit_pending(batch.batch_id)
        for sid in ids:
            self.oplog.record(year=year, operator_id=SYSTEM_OPERATOR, operator_role=Role.SYSTEM.value,
                              op_type=OperationType.ALLOCATION, target_type="Student", target_id=sid)
        return ids

    def pending_students(self, year: int) -> list[str]:
        batch = self.batches.published(year)
        if batch is None:
            return []
        rows = self.results.list(batch.batch_id, status=AllocationStatus.PENDING.value)
        return [r.MatchingResult.student_id for r in rows]
