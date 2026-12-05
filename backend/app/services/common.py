"""跨模組共用的 Service：OperationLogService、NotificationService。

所有 Service 都只操作傳入的 Session、不自行 commit；交易由呼叫端（Controller／背景任務）的
UnitOfWork 決定。這樣同一個 Service 可以被多個流程重複使用。
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.adapters.external import EmailSender
from app.core.config import get_settings
from app.core.enums import OperationType, Role
from app.models import Notification, OperationLog
from app.repositories.core import NotificationRepository, OperationLogRepository, StudentRepository

log = logging.getLogger(__name__)

SYSTEM_OPERATOR = "SYSTEM"


def now() -> datetime:
    return datetime.now(timezone.utc)


def current_year() -> int:
    return get_settings().current_academic_year


def local_time(dt: datetime, pattern: str = "%m/%d %H:%M") -> str:
    """把資料庫的 UTC 時間轉成顯示時區（台灣 UTC+8）的文字，通知與錯誤訊息共用同一種格式。"""
    tz = timezone(timedelta(hours=get_settings().display_utc_offset_hours))
    return dt.astimezone(tz).strftime(pattern)


class OperationLogService:
    """[7.4] 只可新增；與資料變更在同一交易內寫入。"""

    def __init__(self, db: Session):
        self.repo = OperationLogRepository(db)
        self.students = StudentRepository(db)

    def record(self, *, year: int, operator_id: str, operator_role: str, op_type: OperationType,
               target_type: str, target_id, success: bool = True) -> None:
        self.repo.append(OperationLog(
            academic_year=year, operator_id=operator_id, operator_role=operator_role,
            operation_type=op_type.value, target_type=target_type, target_id=str(target_id),
            result_status="成功" if success else "失敗"))

    def search(self, year, op_type, status):
        return self.repo.search(year, op_type, status)

    def search_with_names(self, year, op_type, status) -> list[dict]:
        """附上操作者姓名：學生取自 Student 表；職員帳號由 Portal 管理，本系統不存姓名。"""
        logs = self.repo.search(year, op_type, status)
        names = {sid: s.full_name for sid, s in self.students.get_many(
            [lg.operator_id for lg in logs if lg.operator_role == Role.STUDENT.value]).items()}
        return [{**{c: getattr(lg, c) for c in ("log_id", "academic_year", "operator_id", "operator_role",
                                                 "operation_type", "target_type", "target_id", "result_status",
                                                 "created_at")},
                 "operator_name": names.get(lg.operator_id)} for lg in logs]


class NotificationService:
    """[5.1] 每個通知事件一個方法（文件 B 5.1 的事件清單），任何流程都能直接呼叫。"""

    def __init__(self, db: Session):
        self.repo = NotificationRepository(db)
        self.students = StudentRepository(db)
        self.email = EmailSender()

    # ---- 底層 ----
    def notify(self, student_ids, ntype: str, title: str, content: str, link: str | None = None,
               dedupe: bool = False) -> None:
        for sid in sorted(set(student_ids)):
            if dedupe and self.repo.exists(sid, ntype, title[:50], content[:200]):
                continue
            self.repo.add(Notification(student_id=sid, notification_type=ntype, title=title[:50],
                                       content=content[:200], link_url=link, is_read=False))
            if get_settings().smtp_enabled:
                st = self.students.get(sid)
                if st:
                    try:
                        self.email.send(st.email, title, content)
                    except Exception:   # Email 為選配，失敗只記 log
                        log.exception("email failed to %s", sid)

    # ---- 組隊 ----
    def team_invited(self, members, leader_name: str, reply_deadline: datetime) -> None:
        self.notify(members, "組隊邀請", f"{leader_name} 邀請您組隊",
                    f"請於 {local_time(reply_deadline)} 前回覆組隊邀請。", "/student/team")

    def member_replied(self, leader_id: str, member_id: str) -> None:
        m = self.students.get(member_id)
        name = m.full_name if m else member_id
        who = f"{name}（{m.department}{m.current_year_level}）" if m else member_id
        self.notify([leader_id], "成員回覆", f"{name} 已同意組隊", f"{who} 已同意加入隊伍。", "/student/team")

    def team_formed(self, everyone, leader_id: str, application_deadline: datetime) -> None:
        self.notify(everyone, "隊伍成立", "隊伍已成立", "全體成員已同意，隊伍成立。", "/student/team")
        self.notify([leader_id], "提醒提出申請", "請代表全隊提出住宿申請",
                    f"請於 {local_time(application_deadline)} 前送出。", "/student/apply")

    def team_cancelled(self, everyone, reason: str) -> None:
        self.notify(everyone, "隊伍作廢", "隊伍已取消", f"{reason}您可改以個人身分申請或重新組隊。", "/student/team")

    # ---- 申請與審核 ----
    def application_submitted(self, members) -> None:
        self.notify(members, "住宿申請送出", "隊長已送出住宿申請",
                    "隊長已代表全隊送出住宿申請，您可查看共同的志願與問卷內容。", "/student/status")

    def review_result(self, targets, approved: bool, reason: str | None, can_reapply: bool,
                      auto: bool = False) -> None:
        if approved:
            content = ("住宿申請期限已截止，系統已自動核准您的申請，請等待正式媒合結果。" if auto
                       else "您的住宿申請已核准，請等待正式媒合結果。")
            self.notify(targets, "審核結果", "住宿申請已核准", content, "/student/status")
        else:
            tail = "請於住宿申請期限前重新提出一份新的申請。" if can_reapply else "住宿申請期限已截止，本學年度無法再重新申請。"
            # 還能重新申請 → 直接帶到申請頁；不能再申請 → 帶到申請進度
            self.notify(targets, "審核結果", "住宿申請遭駁回", f"駁回原因：{reason}。{tail}",
                        "/student/apply" if can_reapply else "/student/status")

    # ---- 結果 ----
    def results_published(self, student_ids) -> None:
        self.notify(student_ids, "結果公布", "宿舍分配結果已公布",
                    "請於床位確認期限前確認或放棄床位。", "/student/result")

    def deadline_reminder(self, student_ids, title: str, content: str, link: str) -> None:
        self.notify(student_ids, "期限提醒", title, content, link, dedupe=True)

    # ---- 查詢 ----
    def list_for(self, student_id: str):
        return self.repo.list_for(student_id)

    def mark_read(self, student_id: str, notification_id: int) -> int:
        return self.repo.mark_read(student_id, notification_id)
