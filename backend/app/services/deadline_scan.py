"""DeadlineScanTask 的流程（系統角色的 Controller）：重用與學生端完全相同的 Service。

  住宿申請截止     → ReviewService.auto_approve_pending + NotificationService.review_result（待審核一律核准）
  組隊回覆截止     → TeamService.cancel             + NotificationService.team_cancelled
  住宿申請截止     → TeamService.cancel（無有效申請） + NotificationService.team_cancelled
  床位確認截止     → ResultService.forfeit_all_pending
  期限前 N 小時    → NotificationService.deadline_reminder（去重）
"""
from __future__ import annotations

from datetime import timedelta

from app.core.config import get_settings
from app.core.database import UnitOfWork
from app.core.enums import MemberDecision, Role
from app.services.common import SYSTEM_OPERATOR, NotificationService, current_year, local_time, now
from app.services.admin_services import ReviewService
from app.services.result_service import ResultService
from app.services.schedule_service import Phase, ScheduleService
from app.services.team_service import TeamService


def scan_deadlines() -> dict:
    year, out = current_year(), {}
    uow = UnitOfWork()
    try:
        for name, step in (("auto_approved", auto_approve_pending), ("expired_teams", _cancel_expired_teams),
                           ("unsubmitted_teams", _cancel_unsubmitted),
                           ("forfeited", _forfeit_expired), ("reminders", _send_reminders)):
            with uow.transaction() as db:            # 每一項各自一個交易，互不影響
                out[name] = step(db, year)
    finally:
        uow.close()
    return out


def auto_approve_pending(db, year: int) -> int:
    """住宿申請截止後，仍待審核的申請由系統自動核准並通知學生。正式媒合啟動前也會先呼叫一次。"""
    if not ScheduleService(db).in_phase(year, Phase.AFTER_APPLICATION):
        return 0
    reviews, notify = ReviewService(db), NotificationService(db)
    approved = reviews.auto_approve_pending(year)
    for app in approved:
        notify.review_result(reviews.people_of(app), True, None, False, auto=True)
    return len(approved)


def _cancel_expired_teams(db, year: int) -> int:
    if not ScheduleService(db).in_phase(year, Phase.AFTER_TEAM_REPLY):
        return 0
    teams, notify = TeamService(db), NotificationService(db)
    expired = teams.pending_teams(year)
    for team in expired:
        teams.cancel(team, SYSTEM_OPERATOR, Role.SYSTEM.value)
        notify.team_cancelled(teams.everyone(team), "組隊回覆期限已截止且有成員未回覆，隊伍已作廢。")
    return len(expired)


def _cancel_unsubmitted(db, year: int) -> int:
    if not ScheduleService(db).in_phase(year, Phase.AFTER_APPLICATION):
        return 0
    teams, notify = TeamService(db), NotificationService(db)
    targets = teams.formed_without_application(year)
    for team in targets:
        teams.cancel(team, SYSTEM_OPERATOR, Role.SYSTEM.value)
        notify.team_cancelled(teams.everyone(team), "住宿申請期限已截止，隊伍沒有有效的住宿申請，已自動取消。")
    return len(targets)


def _forfeit_expired(db, year: int) -> int:
    if not ScheduleService(db).in_phase(year, Phase.AFTER_CONFIRM):
        return 0
    return len(ResultService(db).forfeit_all_pending(year))


def _send_reminders(db, year: int) -> int:
    dl = ScheduleService(db).get(year)
    t, window = now(), timedelta(hours=get_settings().reminder_hours_before)
    teams, notify, sent = TeamService(db), NotificationService(db), 0

    # 標題不帶學年度；去重以「標題＋內容」判斷，內容含截止時間，期程調整後會再提醒一次
    if t < dl.team_reply_deadline <= t + window:
        for team in teams.pending_teams(year):
            ids = [m.student_id for m in team.members if m.participation_decision == MemberDecision.PENDING.value]
            notify.deadline_reminder(ids, "組隊回覆期限將至",
                                     f"請於 {local_time(dl.team_reply_deadline)} 前回覆組隊邀請。", "/student/team")
            sent += len(ids)
    if t < dl.application_deadline <= t + window:
        for team in teams.formed_without_application(year):
            ids = teams.everyone(team)
            notify.deadline_reminder(ids, "住宿申請期限將至",
                                     f"隊伍尚未送出住宿申請，請於 {local_time(dl.application_deadline)} 前送出，"
                                     "截止後隊伍將自動取消。", "/student/apply")
            sent += len(ids)
    if t < dl.allocation_confirm_deadline <= t + window:
        ids = ResultService(db).pending_students(year)
        notify.deadline_reminder(ids, "床位確認期限將至",
                                 f"請於 {local_time(dl.allocation_confirm_deadline)} 前確認床位，逾期未確認將視為放棄。",
                                 "/student/result")
        sent += len(ids)
    return sent
