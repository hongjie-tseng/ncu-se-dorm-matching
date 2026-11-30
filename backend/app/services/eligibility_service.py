"""資格檢查（可重用）：學籍、有效申請、所屬隊伍、性別、學生列鎖定。

原本這些檢查分別寫在 application_service 與 team_service 裡（重複），
現在集中於此，被 1.1 登入、2.1 載入資格、2.1 送出申請、3.1 發起組隊共用。
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.adapters.external import EnrollmentInfo, RegistrarAdapter
from app.core.enums import EnrollmentStatus, TeamStatus
from app.core.errors import Conflict, Forbidden
from app.models import TeamApplication
from app.repositories.core import ApplicationRepository, StudentRepository, TeamRepository


class EligibilityService:
    def __init__(self, db: Session, registrar: RegistrarAdapter):
        self.registrar = registrar
        self.students = StudentRepository(db)
        self.apps = ApplicationRepository(db)
        self.teams = TeamRepository(db)

    # ------------------------------------------------------------ 原子檢查
    def lock_students(self, student_ids) -> None:
        """每位學生的申請／組隊互斥鎖（依學號排序，避免死結）。"""
        self.students.lock_many(list(student_ids))

    def enrollment_problem(self, student_id: str) -> tuple[EnrollmentInfo | None, str | None]:
        """向校務系統查學籍；在學則同步到 Student 表。回傳 (資料, 問題描述)。"""
        info = self.registrar.get_enrollment(student_id)
        if info is None:
            return None, "查無學籍資料"
        if info.enrollment_status != EnrollmentStatus.ENROLLED.value:
            return info, f"學籍狀態為「{info.enrollment_status}」，非在學"
        self.students.upsert(**info.__dict__)
        return info, None

    def ensure_enrolled(self, student_id: str) -> EnrollmentInfo:
        info, problem = self.enrollment_problem(student_id)
        if problem:
            raise Forbidden("NOT_ENROLLED", f"{problem}，無法使用本系統", "如有疑問請洽註冊組。")
        return info

    def has_active_application(self, student_id: str, year: int) -> bool:
        return self.apps.find_active_by_applicant(student_id, year) is not None

    def active_team_of(self, student_id: str, year: int) -> TeamApplication | None:
        return self.teams.find_active_team_of(student_id, year)

    def gender_of(self, student_id: str) -> str:
        return self.students.get(student_id).gender

    # ------------------------------------------------------------ 組合檢查（仍然可重用）
    def applicant_role(self, student_id: str, year: int) -> tuple[str, TeamApplication | None]:
        """判斷學生能以什麼身分提出住宿申請：('個人', None) 或 ('組隊', team)。不能申請時拋錯。"""
        if self.has_active_application(student_id, year):
            raise Conflict("ALREADY_APPLIED", "您本學年度已有有效申請（待審核或核准）",
                           "請至「申請與組隊狀態查詢」查看。")
        team = self.active_team_of(student_id, year)
        if team is None:
            return "個人", None
        if team.team_status == TeamStatus.PENDING.value:
            raise Conflict("TEAM_PENDING", "您所屬的隊伍尚待成員確認",
                           "隊伍成立後由隊長提出；若隊伍作廢，可改為個人申請。")
        if team.initiator_student_id != student_id:
            raise Forbidden("NOT_TEAM_LEADER", "住宿申請須由隊長代表全隊提出")
        if self.apps.find_active_by_team(team.team_application_id):
            raise Conflict("TEAM_ALREADY_APPLIED", "您的隊伍已有有效申請")
        return "組隊", team

    def free_for_team(self, student_id: str, year: int) -> str | None:
        """可否加入新隊伍；不行時回傳原因。"""
        if self.has_active_application(student_id, year):
            return "已有有效住宿申請"
        if self.active_team_of(student_id, year):
            return "已屬於其他待確認或已成立的隊伍"
        return None
