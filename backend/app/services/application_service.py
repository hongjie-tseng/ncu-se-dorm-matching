"""[2.1, 2.2] 住宿申請：只負責「申請本身」— 表單驗證、建立、查詢、擁有者檢查。

期限、資格、通知由其他 Service 負責，流程由 Controller 串接。
"""
from __future__ import annotations

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.enums import LIFESTYLE_OPTIONS, MatchingPriority, ReviewStatus
from app.core.errors import BusinessError, Conflict, Forbidden, NotFound
from app.models import DormApplication, DormInterest, DormPreference, LifestylePreference
from app.repositories.core import (
    ApplicationRepository,
    DormitoryRepository,
    InterestRepository,
    TeamRepository,
)
from app.services.common import now

PRIVACY_NOTICE = "您填寫的生活習慣與興趣類別，將提供給同房室友查看（不含帳號與完整申請資料）。"


class ApplicationService:
    def __init__(self, db: Session):
        self.db = db
        self.apps = ApplicationRepository(db)
        self.teams = TeamRepository(db)
        self.dorms = DormitoryRepository(db)
        self.interests = InterestRepository(db)

    def dorm_options(self, gender: str) -> list[dict]:
        return [{"dormitory_id": d.dormitory_id, "dormitory_name": d.dormitory_name}
                for d in self.dorms.list(gender=gender, active_only=True)]

    def validate_form(self, p, gender: str) -> None:
        errors = {}
        prefs = list(p.dorm_preferences)
        if len(prefs) != 3 or len(set(prefs)) != 3:
            errors["dorm_preferences"] = "必須排序三個不重複的宿舍志願"
        allowed = {d["dormitory_id"] for d in self.dorm_options(gender)}
        if any(d not in allowed for d in prefs):
            errors["dorm_preferences"] = "志願只能從與您同性別且啟用中的宿舍中選擇"
        for field, options in LIFESTYLE_OPTIONS.items():
            if getattr(p.lifestyle, field, None) not in options:
                errors[f"lifestyle.{field}"] = f"請從固定選項中選擇：{'／'.join(options)}"
        if not p.interest_ids:
            errors["interest_ids"] = "至少勾選一項興趣"
        elif not set(p.interest_ids) <= self.interests.all_ids():
            errors["interest_ids"] = "包含不存在的興趣類別"
        if p.matching_priority not in {m.value for m in MatchingPriority}:
            errors["matching_priority"] = "請選擇「興趣為主」或「生活習慣為主」"
        if errors:
            raise BusinessError("INVALID_FORM", "申請資料不完整或有誤", "請修正標示的欄位後再送出。", errors)

    def create(self, student_id: str, team_id: int | None, year: int, p) -> DormApplication:
        """一次寫入 DormApplication + LifestylePreference + 3×DormPreference + DormInterest。"""
        app = DormApplication(application_student_id=student_id, team_application_id=team_id,
                              academic_year=year, submitted_at=now(), review_status=ReviewStatus.PENDING.value)
        self.db.add(app)
        try:
            self.db.flush()                     # 部分唯一索引在此擋下並行送出
        except IntegrityError:
            raise Conflict("ALREADY_APPLIED", "您本學年度已有有效申請（待審核或核准）")
        self.db.add(LifestylePreference(application_id=app.application_id, matching_priority=p.matching_priority,
                                        **{k: getattr(p.lifestyle, k) for k in LIFESTYLE_OPTIONS}))
        for rank, dorm_id in enumerate(p.dorm_preferences, start=1):
            self.db.add(DormPreference(application_id=app.application_id, preference_rank=rank,
                                       dormitory_id=dorm_id))
        for iid in sorted(set(p.interest_ids)):
            self.db.add(DormInterest(application_id=app.application_id, interest_id=iid))
        return app

    # ------------------------------------------------------------ 查詢
    def list_for_student(self, student_id: str, year: int) -> list[DormApplication]:
        team_ids = [t.team_application_id for t in self.teams.list_of_student(student_id, year)]
        return self.apps.list_for_student(student_id, team_ids, year)

    def active_of_team(self, team_id: int) -> DormApplication | None:
        return self.apps.find_active_by_team(team_id)

    def get_owned(self, student_id: str, application_id: int) -> DormApplication:
        """資源擁有者檢查：本人的申請，或自己所屬隊伍的申請。"""
        app = self.apps.get(application_id)
        if app is None:
            raise NotFound("NOT_FOUND", "查無此申請")
        if app.application_student_id == student_id:
            return app
        if app.team_application_id:
            team = self.teams.get(app.team_application_id)
            if student_id in {m.student_id for m in team.members}:
                return app
        raise Forbidden("NOT_OWNER", "只能查看與自己有關的申請")
