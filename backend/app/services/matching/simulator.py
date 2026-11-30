"""[8.5 建議新增] 學生資料模擬：產生模擬學生與申請（含組隊、問卷、志願），供測試媒合使用。

- 兩種來源：
  均勻分布：每題選項機率相同
  歷年分布：依指定學年度實際問卷的選項比例、興趣勾選率、媒合偏好比例、宿舍熱門度抽樣
- 以 seed 控制，同樣的規格與 seed 必得同一份資料（可重現）。
- 產生時就保證可行（3／4 人隊伍不超過 4 人房數、2 人隊伍放得下、總人數不超過床位），
  讓測試媒合不會因資料本身不合理而失敗。
- 本檔為純產生器（不碰資料庫），存取資料庫的部分在 simulation_service.py。
"""
from __future__ import annotations

import random
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from app.core.enums import LIFESTYLE_FIELDS, LIFESTYLE_OPTIONS, MatchingPriority
from app.services.matching.engine import FeasibilityChecker, MatchingUnit, RoomSlot


class SimulationError(ValueError):
    """模擬規格不合理（Service 層會轉成 BusinessError 回給前端）。"""

SOURCE_UNIFORM = "均勻分布"
SOURCE_HISTORICAL = "歷年分布"


# ====================================================================== 規格與分布
@dataclass(frozen=True)
class SimulationSpec:
    seed: int = 1
    male_count: int | None = None          # None → 依床位自動：fill_ratio × 可用床位
    female_count: int | None = None
    fill_ratio: float = 0.9
    team_size_weights: dict = field(default_factory=lambda: {"1": 70, "2": 15, "3": 8, "4": 7})
    min_interests: int = 1
    max_interests: int = 5
    submit_spread_days: int = 14

    def weights(self) -> dict[int, float]:
        return {int(k): float(v) for k, v in self.team_size_weights.items()}


@dataclass
class AnswerDistribution:
    lifestyle: dict[str, dict[str, float]]          # 題目 → {選項: 權重}
    interest_prob: dict[int, float]                 # 興趣 → 被勾選的相對權重
    interest_priority_ratio: float                  # 選「興趣為主」的比例
    dorm_popularity: dict[int, float]               # 宿舍 → 被選為志願的相對權重

    @classmethod
    def uniform(cls, interest_ids) -> "AnswerDistribution":
        return cls({f: {o: 1.0 for o in opts} for f, opts in LIFESTYLE_OPTIONS.items()},
                   {i: 1.0 for i in interest_ids}, 0.5, {})


# ====================================================================== 純產生器（不碰資料庫）
class StudentDataSimulator:
    def generate(self, spec: SimulationSpec, rooms: list[RoomSlot], dist: AnswerDistribution) -> list[MatchingUnit]:
        rnd = random.Random(spec.seed)
        units: list[MatchingUnit] = []
        base = datetime(2026, 1, 1, tzinfo=timezone.utc)
        seq = 0
        for gender in ("男", "女"):
            g_rooms = [r for r in rooms if r.gender == gender]
            dorms = sorted({r.dormitory_id for r in g_rooms})
            beds = sum(r.capacity for r in g_rooms)
            target = spec.male_count if gender == "男" else spec.female_count
            if target is None:
                target = int(beds * spec.fill_ratio)
            if target == 0:
                continue
            if len(dorms) < 3:
                raise SimulationError(f"{gender}生可用宿舍不足 3 棟，無法產生三個志願")
            if target > beds:
                raise SimulationError(f"{gender}生人數 {target} 超過可用床位 {beds}")

            caps = Counter(r.capacity for r in g_rooms)
            big = pairs = people = 0
            sizes, weights = list(spec.weights()), list(spec.weights().values())
            while people < target:
                size = min(rnd.choices(sizes, weights)[0], target - people)
                # 產生時就守住可行性條件（同 FeasibilityChecker）
                if size >= 3 and big + 1 > caps[4]:
                    size = 1
                if size == 2 and 2 * (caps[4] - big) + caps[2] < pairs + 1:
                    size = 1
                big += size >= 3
                pairs += size == 2
                people += size
                seq += 1
                ids = tuple(f"SIM{spec.seed % 10000:04d}{'M' if gender == '男' else 'F'}{seq * 10 + k:07d}"
                            for k in range(size))
                units.append(self._unit(rnd, seq, ids, gender, dorms, dist, spec, base))

        shortages = []
        for gender in ("男", "女"):
            shortages += FeasibilityChecker().check([u for u in units if u.gender == gender],
                                                    [r for r in rooms if r.gender == gender], gender)
        if shortages:
            raise SimulationError("；".join(s.message() for s in shortages))
        return units

    @staticmethod
    def _pick(rnd: random.Random, weights: dict) -> object:
        keys = sorted(weights, key=str)
        return rnd.choices(keys, [weights[k] for k in keys])[0]

    def _unit(self, rnd, seq, ids, gender, dorms, dist: AnswerDistribution, spec: SimulationSpec, base) -> MatchingUnit:
        lifestyle = tuple(self._pick(rnd, dist.lifestyle[f]) for f in LIFESTYLE_FIELDS)
        k = rnd.randint(spec.min_interests, spec.max_interests)
        pool = dict(dist.interest_prob)
        chosen = set()
        while len(chosen) < min(k, len(pool)):
            chosen.add(self._pick(rnd, {i: w for i, w in pool.items() if i not in chosen and w > 0} or
                                  {i: 1.0 for i in pool if i not in chosen}))
        dorm_w = {d: dist.dorm_popularity.get(d, 1.0) or 0.01 for d in dorms}
        prefs = []
        while len(prefs) < 3:
            prefs.append(self._pick(rnd, {d: w for d, w in dorm_w.items() if d not in prefs}))
        priority = (MatchingPriority.INTEREST if rnd.random() < dist.interest_priority_ratio
                    else MatchingPriority.LIFESTYLE).value
        return MatchingUnit(unit_id=seq, student_ids=ids, gender=gender, interests=frozenset(chosen),
                            lifestyle=lifestyle, priority=priority, preferences=tuple(prefs),
                            submitted_at=base + timedelta(minutes=rnd.randint(0, spec.submit_spread_days * 1440)))


# ====================================================================== 序列化
def unit_to_json(u: MatchingUnit) -> dict:
    return {"unit_id": u.unit_id, "student_ids": list(u.student_ids), "gender": u.gender,
            "interests": sorted(u.interests), "lifestyle": list(u.lifestyle), "priority": u.priority,
            "preferences": list(u.preferences), "submitted_at": u.submitted_at.isoformat()}


def unit_from_json(d: dict) -> MatchingUnit:
    return MatchingUnit(d["unit_id"], tuple(d["student_ids"]), d["gender"], frozenset(d["interests"]),
                        tuple(d["lifestyle"]), d["priority"], tuple(d["preferences"]),
                        datetime.fromisoformat(d["submitted_at"]))


def summarize(units: list[MatchingUnit]) -> dict:
    """資料集摘要：給開發者確認模擬資料是否合理。"""
    by_size = Counter(u.size for u in units)
    return {
        "students": sum(u.size for u in units),
        "by_gender": dict(Counter(u.gender for u in units for _ in u.student_ids)),
        "units_by_size": {str(k): v for k, v in sorted(by_size.items())},
        "priority": dict(Counter(u.priority for u in units)),
        "lifestyle": {f: dict(Counter(u.lifestyle[i] for u in units)) for i, f in enumerate(LIFESTYLE_FIELDS)},
    }
