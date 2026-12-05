"""[7.5] 作業期程設定＋期程檢查。

ensure_phase() 被 2.1、3.1、3.2、4.2、4.3、7.2 與背景排程共用，期限判斷只寫一次。
"""
from __future__ import annotations

from datetime import datetime
from enum import Enum

from sqlalchemy.orm import Session

from app.core.enums import OperationType, Role
from app.core.errors import BusinessError, Forbidden
from app.models import AnnualDeadline
from app.repositories.core import DeadlineRepository, MatchingBatchRepository
from app.services.common import OperationLogService, local_time, now


class Phase(str, Enum):
    TEAM_INITIATE = "組隊發起"          # now <= team_initiate_deadline
    TEAM_REPLY = "組隊回覆"             # now <= team_reply_deadline
    APPLICATION = "住宿申請"            # application_open_at <= now <= application_deadline
    AFTER_APPLICATION = "申請截止後"     # now > application_deadline
    CONFIRM = "床位確認"                # now <= allocation_confirm_deadline
    AFTER_CONFIRM = "確認截止後"         # now > allocation_confirm_deadline
    AFTER_TEAM_REPLY = "組隊回覆截止後"   # now > team_reply_deadline


class ScheduleService:
    FIELDS = ("team_initiate_deadline", "team_reply_deadline", "application_open_at",
              "application_deadline", "allocation_confirm_deadline")

    def __init__(self, db: Session):
        self.db = db
        self.repo = DeadlineRepository(db)
        self.batches = MatchingBatchRepository(db)
        self.oplog = OperationLogService(db)

    # ------------------------------------------------------------ 查詢與檢查（可重用）
    def get(self, year: int) -> AnnualDeadline:
        dl = self.repo.get(year)
        if dl is None:
            raise BusinessError("NO_SCHEDULE", f"{year} 學年度尚未設定作業期程")
        return dl

    def in_phase(self, year: int, phase: Phase, at: datetime | None = None) -> bool:
        dl, t = self.get(year), at or now()
        return {
            Phase.TEAM_INITIATE: t <= dl.team_initiate_deadline,
            Phase.TEAM_REPLY: t <= dl.team_reply_deadline,
            Phase.AFTER_TEAM_REPLY: t > dl.team_reply_deadline,
            Phase.APPLICATION: dl.application_open_at <= t <= dl.application_deadline,
            Phase.AFTER_APPLICATION: t > dl.application_deadline,
            Phase.CONFIRM: t <= dl.allocation_confirm_deadline,
            Phase.AFTER_CONFIRM: t > dl.allocation_confirm_deadline,
        }[phase]

    def ensure_phase(self, year: int, phase: Phase) -> AnnualDeadline:
        dl = self.get(year)
        if not self.in_phase(year, phase):
            hint = {
                Phase.TEAM_INITIATE: "可改以個人身分提出住宿申請。",
                Phase.APPLICATION: f"申請期間：{local_time(dl.application_open_at, '%Y/%m/%d %H:%M')} ～ "
                                   f"{local_time(dl.application_deadline, '%Y/%m/%d %H:%M')}",
            }.get(phase)
            raise Forbidden("NOT_IN_PERIOD", f"目前不在「{phase.value}」期間", hint)
        return dl

    def known_years(self, current: int) -> list[dict]:
        """有作業期程、申請或正式批次的學年度（含當學年度），新到舊。"""
        years = set(self.repo.years()) | set(self.batches.years()) | {current}
        return [{"academic_year": y, "is_current": y == current, "is_past": y < current,
                 "has_schedule": self.repo.get(y) is not None, "published": self.batches.exists_published(y)}
                for y in sorted(years, reverse=True)]

    # ------------------------------------------------------------ 7.5 設定
    def set_schedule(self, year: int, admin_id: str, values: dict) -> AnnualDeadline:
        v = values
        errors = []
        if v["team_initiate_deadline"] < v["application_open_at"]:
            errors.append("組隊發起期限不可早於住宿申請開放時間")
        if not v["team_initiate_deadline"] < v["team_reply_deadline"]:
            errors.append("組隊發起期限須早於組隊回覆期限")
        if not v["team_reply_deadline"] < v["application_deadline"]:
            errors.append("組隊回覆期限須早於住宿申請期限")
        if not v["application_open_at"] < v["application_deadline"]:
            errors.append("住宿申請開放時間須早於住宿申請期限")
        if not v["application_deadline"] < v["allocation_confirm_deadline"]:
            errors.append("床位確認期限須晚於住宿申請期限")
        published = self.batches.published(year)
        if published and not v["allocation_confirm_deadline"] > published.published_at:
            errors.append("床位確認期限須晚於正式媒合結果公布時間")
        if errors:
            raise BusinessError("INVALID_SCHEDULE", "期程設定不合理", details={"errors": errors})

        dl = self.repo.get(year)
        if dl is None:
            dl = AnnualDeadline(academic_year=year, **{k: v[k] for k in self.FIELDS})
            self.db.add(dl)
            self.db.flush()
        else:
            for k in self.FIELDS:
                setattr(dl, k, v[k])
        self.oplog.record(year=year, operator_id=admin_id, operator_role=Role.ADMIN.value,
                          op_type=OperationType.SCHEDULE, target_type="AnnualDeadline", target_id=dl.deadline_id)
        return dl
