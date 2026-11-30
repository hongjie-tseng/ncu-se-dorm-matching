"""[6.1, 6.2] 宿舍管理、[7.1] 申請審核、[7.3] 分配狀態查詢。"""
from __future__ import annotations

from collections import Counter

from sqlalchemy.orm import Session

from app.core.enums import DormStatus, Gender, OperationType, ReviewStatus, Role, RoomStatus
from app.core.errors import BusinessError, Conflict, NotFound
from app.models import Bed, DormApplication, Dormitory, Room
from app.repositories.core import (
    ApplicationRepository,
    DormitoryRepository,
    MatchingBatchRepository,
    MatchingResultRepository,
    TeamRepository,
)
from app.services.common import OperationLogService, now

MIN_ACTIVE_DORMS_PER_GENDER = 3


class DormitoryService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = DormitoryRepository(db)
        self.batches = MatchingBatchRepository(db)

    def validate_active_count(self, gender: str, delta: int = 0) -> None:
        if self.repo.count_active(gender) + delta < MIN_ACTIVE_DORMS_PER_GENDER:
            raise Conflict("MIN_ACTIVE_DORMS", f"{gender}生宿舍至少須有 {MIN_ACTIVE_DORMS_PER_GENDER} 棟啟用中",
                           "確保學生能排滿三個志願。")

    def create_dormitory(self, name: str, gender: str, floors: int, status: str, description: str | None):
        if gender not in {g.value for g in Gender}:
            raise BusinessError("INVALID_GENDER", "性別規定只能是男或女")
        if self.repo.name_exists(name):
            raise Conflict("DUP_NAME", "宿舍名稱不得重複")
        d = Dormitory(dormitory_name=name, gender_policy=gender, total_floors=floors,
                      dormitory_status=status, description=description)
        self.db.add(d)
        self.db.flush()
        return d

    def update_dormitory(self, dormitory_id: int, **fields):
        d = self.repo.get(dormitory_id)
        if d is None:
            raise NotFound("NOT_FOUND", "查無宿舍")
        if "dormitory_name" in fields and self.repo.name_exists(fields["dormitory_name"], dormitory_id):
            raise Conflict("DUP_NAME", "宿舍名稱不得重複")
        if fields.get("dormitory_status") == DormStatus.INACTIVE.value and \
                d.dormitory_status == DormStatus.ACTIVE.value:
            self.validate_active_count(d.gender_policy, -1)
        for k, v in fields.items():
            setattr(d, k, v)
        return d

    def create_room(self, dormitory_id: int, room_number: str, capacity: int, status: str):
        if capacity not in (1, 2, 4):
            raise BusinessError("INVALID_CAPACITY", "房型只能是 1、2、4 人房")
        if self.repo.room_number_exists(dormitory_id, room_number):
            raise Conflict("DUP_ROOM", "同一宿舍內房號不得重複")
        room = Room(dormitory_id=dormitory_id, room_number=room_number, capacity=capacity, room_status=status)
        self.db.add(room)
        self.db.flush()
        for n in range(1, capacity + 1):            # 床位數與房間容量相符
            self.db.add(Bed(room_id=room.room_id, bed_number=n))
        return room

    def update_room_status(self, room_id: int, status: str):
        if status not in {s.value for s in RoomStatus}:
            raise BusinessError("INVALID_STATUS", "房間狀態只能是可用／維修／停用")
        room = self.repo.get_room(room_id)
        if room is None:
            raise NotFound("NOT_FOUND", "查無房間")
        room.room_status = status
        return room

    def list_rooms(self, dormitory_id: int):
        if self.repo.get(dormitory_id) is None:
            raise NotFound("NOT_FOUND", "查無宿舍")
        return self.repo.list_rooms(dormitory_id)

    def get_bed_usage(self, year: int):
        b = self.batches.published(year)
        return self.repo.bed_usage(b.batch_id if b else None)


class ReviewService:
    def __init__(self, db: Session):
        self.apps = ApplicationRepository(db)
        self.teams = TeamRepository(db)
        self.oplog = OperationLogService(db)

    def search(self, year: int, status: str | None, kind: str | None):
        return self.apps.search(year, status, kind)

    def review(self, application_id: int, admin_id: str, approve: bool, reason: str | None) -> DormApplication:
        app = self.apps.lock(application_id)
        if app is None:
            raise NotFound("NOT_FOUND", "查無此申請")
        if app.review_status != ReviewStatus.PENDING.value:
            raise Conflict("ALREADY_REVIEWED", f"此申請已「{app.review_status}」")
        if not approve and not (reason and reason.strip()):
            raise BusinessError("REASON_REQUIRED", "駁回時須填寫原因")
        app.review_status = (ReviewStatus.APPROVED if approve else ReviewStatus.REJECTED).value
        app.reviewed_by_admin, app.reviewed_at = admin_id, now()
        app.rejection_reason = None if approve else reason.strip()[:100]
        self.oplog.record(year=app.academic_year, operator_id=admin_id, operator_role=Role.ADMIN.value,
                          op_type=OperationType.REVIEW, target_type="DormApplication", target_id=app.application_id)
        return app

    def people_of(self, app: DormApplication) -> list[str]:
        """申請代表的所有學生（組隊時含全體成員）。"""
        ids = [app.application_student_id]
        if app.team_application_id:
            ids += [m.student_id for m in self.teams.get(app.team_application_id).members]
        return ids


class AllocationQueryService:
    def __init__(self, db: Session):
        self.batches = MatchingBatchRepository(db)
        self.results = MatchingResultRepository(db)

    def query(self, year: int, dormitory_id: int | None, status: str | None) -> dict:
        b = self.batches.published(year)
        if b is None:
            return {"rows": [], "counts": {}}
        rows = self.results.list(b.batch_id, dormitory_id, status)
        return {
            "rows": [{"student_id": r.MatchingResult.student_id, "name": r.Student.full_name,
                      "gender": r.Student.gender, "dormitory_id": r.Dormitory.dormitory_id,
                      "dormitory_name": r.Dormitory.dormitory_name,
                      "room_number": r.Room.room_number, "bed_number": r.Bed.bed_number,
                      "allocation_status": r.MatchingResult.allocation_status} for r in rows],
            "counts": dict(Counter(r.MatchingResult.allocation_status for r in rows)),
        }
