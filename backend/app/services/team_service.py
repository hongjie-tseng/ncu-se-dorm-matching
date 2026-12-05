"""[3.1, 3.2, 3.3] 組隊：隊伍的建立、狀態轉換（狀態機）與查詢。

狀態機（文件 B 組隊申請狀態機）：
  待成員確認 --全員同意--> 已成立
  待成員確認 --任一拒絕／回覆期限截止有人未回覆--> 已取消
  已成立 --住宿申請期限截止仍無有效住宿申請--> 已取消

本 Service 不檢查期限、不查學籍、不發通知，這些由 Controller／背景任務組合其他 Service 完成。
轉換方法回傳結果，呼叫端依結果決定要發哪種通知。
"""
from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.enums import MemberDecision, OperationType, TeamStatus
from app.core.errors import BusinessError, Conflict, Forbidden, NotFound
from app.models import TeamApplication, TeamMember
from app.repositories.core import ApplicationRepository, StudentRepository, TeamRepository
from app.services.common import OperationLogService, now


@dataclass
class ReplyOutcome:
    team: TeamApplication
    new_status: str           # 待成員確認／已成立／已取消
    changed: bool             # 隊伍狀態是否改變


class TeamService:
    def __init__(self, db: Session):
        self.db = db
        self.teams = TeamRepository(db)
        self.apps = ApplicationRepository(db)
        self.students = StudentRepository(db)
        self.oplog = OperationLogService(db)

    @staticmethod
    def everyone(team: TeamApplication) -> list[str]:
        return [team.initiator_student_id] + [m.student_id for m in team.members]

    def _log(self, team: TeamApplication, operator: str, role: str) -> None:
        self.oplog.record(year=team.academic_year, operator_id=operator, operator_role=role,
                          op_type=OperationType.TEAM_STATUS, target_type="TeamApplication",
                          target_id=team.team_application_id)

    @staticmethod
    def validate_member_list(leader_id: str, member_ids: list[str]) -> list[str]:
        members = [m.strip() for m in member_ids]
        if not 1 <= len(members) <= 3 or len(set(members)) != len(members) or leader_id in members:
            raise BusinessError("INVALID_MEMBERS", "成員須為 1 至 3 位且學號不得重複（不含自己）")
        return members

    # ------------------------------------------------------------ 建立
    def create(self, leader_id: str, members: list[str], year: int, operator_role: str) -> TeamApplication:
        team = TeamApplication(academic_year=year, initiator_student_id=leader_id,
                               team_status=TeamStatus.PENDING.value, team_submitted_at=now())
        self.db.add(team)
        try:
            self.db.flush()
        except IntegrityError:
            raise Conflict("TEAM_EXISTS", "您已有待確認或已成立的隊伍")
        for sid in members:
            self.db.add(TeamMember(team_application_id=team.team_application_id, student_id=sid,
                                   participation_decision=MemberDecision.PENDING.value))
        self.db.flush()
        self.db.refresh(team)
        self._log(team, leader_id, operator_role)
        return team

    # ------------------------------------------------------------ 狀態轉換
    def lock(self, team_id: int) -> TeamApplication:
        team = self.teams.lock_team(team_id)
        if team is None:
            raise NotFound("NOT_FOUND", "查無此隊伍")
        return team

    def record_reply(self, team: TeamApplication, student_id: str, accept: bool, operator_role: str) -> ReplyOutcome:
        member = next((m for m in team.members if m.student_id == student_id), None)
        if member is None:
            raise Forbidden("NOT_MEMBER", "您不是此隊伍的受邀成員")
        if team.team_status != TeamStatus.PENDING.value:
            raise Conflict("TEAM_CLOSED", f"隊伍目前為「{team.team_status}」，無法再回覆")
        if member.participation_decision != MemberDecision.PENDING.value:
            raise Conflict("ALREADY_REPLIED", "您已回覆過此邀請")

        member.participation_decision = (MemberDecision.ACCEPT if accept else MemberDecision.REJECT).value
        member.response_time = now()
        if not accept:
            return self.cancel(team, student_id, operator_role)
        if all(m.participation_decision == MemberDecision.ACCEPT.value for m in team.members):
            team.team_status = TeamStatus.FORMED.value             # 成員名單隨即鎖定
            self._log(team, student_id, operator_role)
            return ReplyOutcome(team, team.team_status, True)
        return ReplyOutcome(team, team.team_status, False)

    def cancel(self, team: TeamApplication, operator: str, operator_role: str) -> ReplyOutcome:
        for m in team.members:                                    # 未回覆視為拒絕
            if m.participation_decision == MemberDecision.PENDING.value:
                m.participation_decision = MemberDecision.REJECT.value
        team.team_status = TeamStatus.CANCELLED.value
        self._log(team, operator, operator_role)
        return ReplyOutcome(team, team.team_status, True)

    # ------------------------------------------------------------ 查詢
    def list_of_student(self, student_id: str, year: int) -> list[TeamApplication]:
        return self.teams.list_of_student(student_id, year)

    def pending_teams(self, year: int) -> list[TeamApplication]:
        return self.teams.list_by_status(year, TeamStatus.PENDING.value)

    def formed_without_application(self, year: int) -> list[TeamApplication]:
        return [t for t in self.teams.list_by_status(year, TeamStatus.FORMED.value)
                if self.apps.find_active_by_team(t.team_application_id) is None]

    def view(self, team: TeamApplication, reply_deadline) -> dict:
        app = self.apps.find_active_by_team(team.team_application_id)
        people = self.students.get_many([team.initiator_student_id, *(m.student_id for m in team.members)])
        leader = people.get(team.initiator_student_id)

        def brief(s):          # 系所＋年級，例如「資管系大一」
            return f"{s.department}{s.current_year_level}" if s else None

        return {
            "team_application_id": team.team_application_id,
            "team_status": team.team_status,
            "leader": team.initiator_student_id,
            "leader_name": leader.full_name if leader else None,
            "leader_brief": brief(leader),
            "members": [{"student_id": m.student_id,
                         "name": people[m.student_id].full_name if m.student_id in people else None,
                         "brief": brief(people.get(m.student_id)),
                         "decision": m.participation_decision,
                         "response_time": m.response_time} for m in team.members],
            "reply_deadline": reply_deadline,
            "leader_not_submitted": team.team_status == TeamStatus.FORMED.value and app is None,
            "application_id": app.application_id if app else None,
        }
