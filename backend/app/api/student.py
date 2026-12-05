"""學生端 Controller：/auth、/applications、/teams、/results、/notifications、/meta。

Controller 負責「流程」：依序呼叫可重用的 Service，放在同一個 uow.transaction() 裡。
Service 負責「規則」：每個只做一件事，可被不同 Controller 與背景任務重複使用。
Controller 不寫 SQL、不寫業務規則（規則都在 Service 裡，以例外回報）。
"""
from typing import Optional

from fastapi import APIRouter, Depends
from fastapi.responses import RedirectResponse

from app import schemas
from app.adapters.external import get_registrar, get_sso_client
from app.core.database import UnitOfWork, get_uow
from app.core.enums import LIFESTYLE_OPTIONS, AllocationStatus, Role, TeamStatus
from app.core.errors import BusinessError
from app.core.security import CurrentUser, current_user, require_role
from app.repositories.core import DeadlineRepository, InterestRepository, StudentRepository
from app.services.application_service import PRIVACY_NOTICE, ApplicationService
from app.services.auth_service import AuthService
from app.services.common import NotificationService, current_year
from app.services.eligibility_service import EligibilityService
from app.services.result_service import ResultService
from app.services.schedule_service import Phase, ScheduleService
from app.services.team_service import TeamService

router = APIRouter(prefix="/api")
student = require_role(Role.STUDENT)


# ================================================================ 1.1 登入
@router.get("/auth/login")
def login(state: str = "x"):
    return RedirectResponse(get_sso_client().authorize_url(state))


@router.get("/auth/callback")
def callback(code: str, uow: UnitOfWork = Depends(get_uow)):
    with uow.transaction() as db:
        return AuthService(get_sso_client(), EligibilityService(db, get_registrar())).login_with_code(code)


@router.post("/auth/login")
def login_with_password(body: schemas.LoginIn, uow: UnitOfWork = Depends(get_uow)):
    """Demo：帳號密碼交給（模擬的）校內 Portal 驗證，本系統不存密碼。"""
    with uow.transaction() as db:
        return AuthService(get_sso_client(), EligibilityService(db, get_registrar())).login_with_password(
            body.account, body.password)


@router.get("/me")
def me(user: CurrentUser = Depends(current_user), uow: UnitOfWork = Depends(get_uow)):
    """目前登入者；學生另附學籍資料（姓名、系所、年級、性別）。"""
    out = {"user_id": user.user_id, "role": user.role, "name": user.name, "academic_year": current_year()}
    if user.role == Role.STUDENT.value:
        s = StudentRepository(uow.session).get(user.user_id)
        if s:
            out.update(name=s.full_name, department=s.department, year_level=s.current_year_level,
                       gender=s.gender)
    return out


@router.get("/health")
def health():
    return {"ok": True}


@router.get("/meta/options")
def options(uow: UnitOfWork = Depends(get_uow)):
    return {"lifestyle": LIFESTYLE_OPTIONS,
            "interests": [{"interest_id": i.interest_id, "interest_name": i.interest_name}
                          for i in InterestRepository(uow.session).all()]}


@router.get("/meta/schedule", response_model=Optional[schemas.ScheduleOut])
def public_schedule(_: CurrentUser = Depends(current_user), uow: UnitOfWork = Depends(get_uow)):
    """各角色都能查看當學年度作業期程（學生端顯示各項期限用）。"""
    return DeadlineRepository(uow.session).get(current_year())


# ================================================================ 2.1 / 2.2 住宿申請
@router.get("/applications/eligibility")
def eligibility(user: CurrentUser = Depends(student), uow: UnitOfWork = Depends(get_uow)):
    db, year = uow.session, current_year()
    dl = ScheduleService(db).ensure_phase(year, Phase.APPLICATION)                    # 期程
    elig = EligibilityService(db, get_registrar())
    kind, team = elig.applicant_role(user.user_id, year)                              # 資格
    return {"kind": kind, "team_id": team.team_application_id if team else None,
            "dorm_options": ApplicationService(db).dorm_options(elig.gender_of(user.user_id)),
            "privacy_notice": PRIVACY_NOTICE, "deadline": dl.application_deadline}


@router.post("/applications", response_model=schemas.ApplicationOut, status_code=201)
def submit_application(body: schemas.ApplicationCreate, user: CurrentUser = Depends(student),
                       uow: UnitOfWork = Depends(get_uow)):
    if not body.privacy_acknowledged:
        raise BusinessError("PRIVACY_NOT_ACK", "請先閱讀並同意室友資料提供告知")
    year = current_year()
    with uow.transaction() as db:
        schedule, elig = ScheduleService(db), EligibilityService(db, get_registrar())
        apps, notify, teams = ApplicationService(db), NotificationService(db), TeamService(db)

        schedule.ensure_phase(year, Phase.APPLICATION)                                # 1. 期程
        elig.lock_students([user.user_id])                                            # 2. 互斥鎖
        kind, team = elig.applicant_role(user.user_id, year)                          # 3. 資格（再次檢查）
        if team is not None:
            team = teams.lock(team.team_application_id)
            if team.team_status != TeamStatus.FORMED.value:
                raise BusinessError("TEAM_STATE_CHANGED", "隊伍狀態已變更，請重新整理")
        apps.validate_form(body, elig.gender_of(user.user_id))                        # 4. 表單
        app = apps.create(user.user_id, team.team_application_id if team else None, year, body)  # 5. 建立
        if team is not None:
            notify.application_submitted([m.student_id for m in team.members])        # 6. 通知
        app_id = app.application_id
    return ApplicationService(uow.session).get_owned(user.user_id, app_id)


@router.get("/applications/mine", response_model=list[schemas.ApplicationOut])
def my_applications(user: CurrentUser = Depends(student), uow: UnitOfWork = Depends(get_uow)):
    return ApplicationService(uow.session).list_for_student(user.user_id, current_year())


@router.get("/applications/{application_id}", response_model=schemas.ApplicationOut)
def get_application(application_id: int, user: CurrentUser = Depends(student), uow: UnitOfWork = Depends(get_uow)):
    return ApplicationService(uow.session).get_owned(user.user_id, application_id)


# ================================================================ 3.1 / 3.2 / 3.3 組隊
@router.post("/teams", status_code=201)
def create_team(body: schemas.TeamCreate, user: CurrentUser = Depends(student), uow: UnitOfWork = Depends(get_uow)):
    year = current_year()
    with uow.transaction() as db:
        schedule, elig = ScheduleService(db), EligibilityService(db, get_registrar())
        teams, notify = TeamService(db), NotificationService(db)

        dl = schedule.ensure_phase(year, Phase.TEAM_INITIATE)                         # 1. 期程
        members = teams.validate_member_list(user.user_id, body.member_student_ids)  # 2. 人數／重複
        elig.lock_students([user.user_id, *members])                                  # 3. 互斥鎖
        problems = {}
        for sid in [user.user_id, *members]:                                          # 4. 資格（重用）
            reason = elig.free_for_team(sid, year)
            if reason is None and sid != user.user_id:
                info, reason = elig.enrollment_problem(sid)
                if reason is None and info.gender != elig.gender_of(user.user_id):
                    reason = "性別與隊長不同"
            if reason:
                problems[sid] = reason
        if problems:
            raise BusinessError("MEMBER_INELIGIBLE", "部分成員不符組隊資格", "請修正標示的學號後重新送出。",
                                problems)
        team = teams.create(user.user_id, members, year, Role.STUDENT.value)          # 5. 建立
        leader = StudentRepository(db).get(user.user_id)
        notify.team_invited(members, leader.full_name, dl.team_reply_deadline)        # 6. 通知
        return teams.view(team, dl.team_reply_deadline)


@router.get("/teams/candidates/{student_id}")
def team_candidate(student_id: str, user: CurrentUser = Depends(student), uow: UnitOfWork = Depends(get_uow)):
    """發起組隊時輸入學號，立即查出對方姓名、系所、年級；不符組隊資格時直接回報原因。"""
    sid = student_id.strip().upper()
    if sid == user.user_id:
        raise BusinessError("SELF", "不需要輸入自己的學號")
    year = current_year()
    with uow.transaction() as db:                     # 查學籍時會同步 Student 表
        elig = EligibilityService(db, get_registrar())
        info, reason = elig.enrollment_problem(sid)
        if reason is None and info.gender != elig.gender_of(user.user_id):
            reason = "性別與隊長不同"
        if reason is None:
            reason = elig.free_for_team(sid, year)
        if reason:
            raise BusinessError("MEMBER_INELIGIBLE", f"無法邀請 {sid}：{reason}")
        return {"student_id": sid, "name": info.full_name, "department": info.department,
                "year_level": info.current_year_level}


@router.get("/teams/mine")
def my_teams(user: CurrentUser = Depends(student), uow: UnitOfWork = Depends(get_uow)):
    db, year = uow.session, current_year()
    teams, dl = TeamService(db), ScheduleService(db).get(year)
    return [teams.view(t, dl.team_reply_deadline) for t in teams.list_of_student(user.user_id, year)]


@router.post("/teams/{team_id}/reply")
def reply_invitation(team_id: int, body: schemas.TeamReply, user: CurrentUser = Depends(student),
                     uow: UnitOfWork = Depends(get_uow)):
    year = current_year()
    with uow.transaction() as db:
        teams, notify = TeamService(db), NotificationService(db)
        dl = ScheduleService(db).ensure_phase(year, Phase.TEAM_REPLY)                 # 1. 期程
        team = teams.lock(team_id)                                                    # 2. 鎖隊伍
        out = teams.record_reply(team, user.user_id, body.accept, Role.STUDENT.value)  # 3. 狀態轉換
        if out.new_status == TeamStatus.CANCELLED.value:                              # 4. 依結果通知
            notify.team_cancelled(teams.everyone(team), "有成員拒絕組隊，隊伍已作廢。")
        elif out.new_status == TeamStatus.FORMED.value:
            notify.team_formed(teams.everyone(team), team.initiator_student_id, dl.application_deadline)
        else:
            notify.member_replied(team.initiator_student_id, user.user_id)
        return teams.view(team, dl.team_reply_deadline)


# ================================================================ 4.1 / 4.2 / 4.3 結果
@router.get("/results/mine")
def my_result(user: CurrentUser = Depends(student), uow: UnitOfWork = Depends(get_uow)):
    db, year = uow.session, current_year()
    schedule = ScheduleService(db)
    result = ResultService(db).result_of(user.user_id, year, schedule.in_phase(year, Phase.AFTER_CONFIRM))
    result["confirm_deadline"] = schedule.get(year).allocation_confirm_deadline
    return result


def _decide(user: CurrentUser, uow: UnitOfWork, target: AllocationStatus):
    year = current_year()
    with uow.transaction() as db:
        ScheduleService(db).ensure_phase(year, Phase.CONFIRM)
        return {"allocation_status": ResultService(db).change_status(user.user_id, year, target).allocation_status}


@router.post("/results/mine/confirm")
def confirm(user: CurrentUser = Depends(student), uow: UnitOfWork = Depends(get_uow)):
    return _decide(user, uow, AllocationStatus.CONFIRMED)


@router.post("/results/mine/forfeit")
def forfeit(user: CurrentUser = Depends(student), uow: UnitOfWork = Depends(get_uow)):
    return _decide(user, uow, AllocationStatus.FORFEITED)


@router.post("/results/mine/satisfaction")
def satisfaction(body: schemas.SatisfactionIn, user: CurrentUser = Depends(student),
                 uow: UnitOfWork = Depends(get_uow)):
    year = current_year()
    with uow.transaction() as db:
        ScheduleService(db).ensure_phase(year, Phase.CONFIRM)
        r = ResultService(db).submit_satisfaction(user.user_id, year, body.satisfied, body.reason)
        return {"satisfaction": r.satisfaction}


# ================================================================ 5.1 通知
@router.get("/notifications", response_model=list[schemas.NotificationOut])
def notifications(user: CurrentUser = Depends(student), uow: UnitOfWork = Depends(get_uow)):
    return NotificationService(uow.session).list_for(user.user_id)


@router.post("/notifications/{notification_id}/read")
def mark_read(notification_id: int, user: CurrentUser = Depends(student), uow: UnitOfWork = Depends(get_uow)):
    with uow.transaction() as db:
        return {"updated": NotificationService(db).mark_read(user.user_id, notification_id)}
