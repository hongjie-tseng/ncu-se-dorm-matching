"""[8.1] 演算法版本、[8.4] 滿意度統計（8.2 測試媒合重用 MatchingJobService；8.5 見 matching/simulation_service）。"""
from __future__ import annotations

from collections import Counter, defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.enums import AllocationStatus, Satisfaction
from app.core.errors import BusinessError, Conflict, Forbidden, NotFound
from app.models import AlgorithmVersion, DormApplication, MatchingResult, TeamMember
from app.repositories.core import AlgorithmVersionRepository, MatchingBatchRepository
from app.services.common import current_year
from app.services.matching.engine import EngineParams


class AlgorithmVersionService:
    def __init__(self, db: Session):
        self.repo = AlgorithmVersionRepository(db)
        self.batches = MatchingBatchRepository(db)

    def create_version(self, code: str, parameters: dict, target_year: int, developer: str) -> AlgorithmVersion:
        if target_year < current_year():
            raise BusinessError("PAST_YEAR", "版本只能指定未來（或當學年度尚未正式媒合）的學年度")
        if self.batches.exists_published(target_year):
            raise Conflict("YEAR_DONE", f"{target_year} 學年度已完成正式媒合，不得套用新版本")
        try:
            params = EngineParams.from_dict(parameters)
        except (TypeError, ValueError) as e:
            raise BusinessError("INVALID_PARAMS", f"參數格式錯誤：{e}")
        return self.repo.add(AlgorithmVersion(version_code=code, parameters=params.to_dict(),
                                              target_academic_year=target_year, created_by=developer,
                                              is_locked=False))

    def update_version(self, version_id: int, parameters: dict) -> AlgorithmVersion:
        v = self.repo.get(version_id)
        if v is None:
            raise NotFound("NOT_FOUND", "查無版本")
        if v.is_locked:
            raise Forbidden("LOCKED", "已用於正式媒合的版本不得修改，請建立新版本")
        v.parameters = EngineParams.from_dict(parameters).to_dict()
        return v

    def list_versions(self):
        return self.repo.list()

    @staticmethod
    def default_parameters() -> dict:
        return EngineParams().to_dict()


class SatisfactionStatsService:
    def __init__(self, db: Session):
        self.db = db
        self.batches = MatchingBatchRepository(db)

    def stats(self, year: int) -> dict:
        b = self.batches.published(year)
        if b is None:
            return {"academic_year": year, "published": False}
        # 參與學生 = 正式批次分配到的所有學生（已確認、已放棄、逾期未確認都算）；
        # 公布時「未填寫」= 全部參與學生，有人填寫後再扣除
        rows = self.db.execute(select(MatchingResult).where(MatchingResult.batch_id == b.batch_id)).scalars().all()
        priority_of = self._priority_by_student(year)
        overall, by_priority, reasons = Counter(), defaultdict(Counter), []
        for r in rows:
            if r.satisfaction is None:
                overall["未填寫"] += 1
                continue
            overall[r.satisfaction] += 1
            by_priority[priority_of.get(r.student_id, "未知")][r.satisfaction] += 1
            if r.satisfaction == Satisfaction.UNSATISFIED.value and r.dissatisfaction_reason:
                reasons.append(r.dissatisfaction_reason)

        def rate(c: Counter) -> float | None:
            n = c[Satisfaction.SATISFIED.value] + c[Satisfaction.UNSATISFIED.value]
            return round(c[Satisfaction.SATISFIED.value] / n, 4) if n else None

        return {"academic_year": year, "published": True, "participants": len(rows),
                "counts": {Satisfaction.SATISFIED.value: overall[Satisfaction.SATISFIED.value],
                           Satisfaction.UNSATISFIED.value: overall[Satisfaction.UNSATISFIED.value],
                           "未填寫": overall["未填寫"]},
                "by_status": {s.value: sum(1 for r in rows if r.allocation_status == s.value) for s in AllocationStatus},
                "satisfied_rate": rate(overall),
                "by_priority": {p: {"counts": dict(c), "satisfied_rate": rate(c)} for p, c in by_priority.items()},
                "dissatisfaction_reasons": reasons, "quality_report": b.quality_report}

    def _priority_by_student(self, year: int) -> dict[str, str]:
        out = {}
        for a in self.db.execute(select(DormApplication).where(DormApplication.academic_year == year)).scalars():
            if a.lifestyle is None:
                continue
            p = a.lifestyle.matching_priority
            out[a.application_student_id] = p
            if a.team_application_id:
                for m in self.db.execute(select(TeamMember).where(
                        TeamMember.team_application_id == a.team_application_id)).scalars():
                    out[m.student_id] = p
        return out
