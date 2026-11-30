"""[8.5] 學生資料模擬的資料庫端：計算歷年分布、建立／讀取模擬資料集（存在 sim.sim_dataset）。"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.enums import LIFESTYLE_OPTIONS, MatchingPriority
from app.core.errors import BusinessError, NotFound
from app.models import DormApplication, DormInterest, DormPreference, LifestylePreference, SimDataset
from app.repositories.core import InterestRepository
from app.services.matching.engine import MatchingUnit, RoomSlot
from app.services.matching.simulator import (
    SOURCE_HISTORICAL,
    AnswerDistribution,
    SimulationError,
    SimulationSpec,
    StudentDataSimulator,
    summarize,
    unit_from_json,
    unit_to_json,
)

class SimulationService:
    def __init__(self, db: Session):
        self.db = db

    def historical_distribution(self, year: int) -> AnswerDistribution:
        """依某學年度實際問卷計算選項比例（拉普拉斯平滑，避免某選項機率為 0）。"""
        q = select(LifestylePreference).join(DormApplication).where(DormApplication.academic_year == year)
        rows = list(self.db.scalars(q))
        if not rows:
            raise BusinessError("NO_HISTORY", f"{year} 學年度沒有問卷資料，無法用歷年分布")
        lifestyle = {f: {o: 1.0 + sum(1 for r in rows if getattr(r, f) == o) for o in opts}
                     for f, opts in LIFESTYLE_OPTIONS.items()}
        ratio = sum(1 for r in rows if r.matching_priority == MatchingPriority.INTEREST.value) / len(rows)

        interest_counts = dict(self.db.execute(
            select(DormInterest.interest_id, func.count()).join(
                DormApplication, DormApplication.application_id == DormInterest.application_id)
            .where(DormApplication.academic_year == year).group_by(DormInterest.interest_id)).all())
        interest_prob = {i: 1.0 + interest_counts.get(i, 0) for i in InterestRepository(self.db).all_ids()}

        pop = defaultdict(float)
        for d, rank, n in self.db.execute(
                select(DormPreference.dormitory_id, DormPreference.preference_rank, func.count()).join(
                    DormApplication, DormApplication.application_id == DormPreference.application_id)
                .where(DormApplication.academic_year == year)
                .group_by(DormPreference.dormitory_id, DormPreference.preference_rank)):
            pop[d] += n * (4 - rank)                 # 第一志願權重較高
        return AnswerDistribution(lifestyle, interest_prob, ratio, dict(pop))

    def create_dataset(self, *, name: str, spec: SimulationSpec, source: str, reference_year: int | None,
                       rooms: list[RoomSlot], created_by: str) -> SimDataset:
        if source == SOURCE_HISTORICAL:
            if reference_year is None:
                raise BusinessError("NEED_YEAR", "歷年分布需指定參考學年度")
            dist = self.historical_distribution(reference_year)
        else:
            dist = AnswerDistribution.uniform(InterestRepository(self.db).all_ids())
        try:
            units = StudentDataSimulator().generate(spec, rooms, dist)
        except SimulationError as e:
            raise BusinessError("SIM_INVALID", f"模擬規格不合理：{e}")
        ds = SimDataset(name=name, source=source, reference_year=reference_year, generator_params=asdict(spec),
                        seed=spec.seed, student_count=sum(u.size for u in units), unit_count=len(units),
                        units=[unit_to_json(u) for u in units], created_by=created_by)
        self.db.add(ds)
        self.db.flush()
        return ds

    def get(self, dataset_id: int) -> SimDataset:
        ds = self.db.get(SimDataset, dataset_id)
        if ds is None:
            raise NotFound("NOT_FOUND", "查無模擬資料集")
        return ds

    def load_units(self, dataset_id: int) -> list[MatchingUnit]:
        return [unit_from_json(d) for d in self.get(dataset_id).units]

    def summary(self, dataset_id: int) -> dict:
        return summarize(self.load_units(dataset_id))

    def list(self) -> list[SimDataset]:
        return list(self.db.scalars(select(SimDataset).order_by(SimDataset.dataset_id.desc())))
