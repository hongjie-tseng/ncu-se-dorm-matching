"""學生資料模擬器：可重現、保證可行、可直接餵給引擎、可依歷年分布抽樣。"""
from collections import Counter

import pytest

from app.core.enums import LIFESTYLE_FIELDS, LIFESTYLE_OPTIONS
from app.services.matching.engine import MatchingEngine
from app.services.matching.simulator import (
    AnswerDistribution,
    SimulationError,
    SimulationSpec,
    StudentDataSimulator,
    summarize,
    unit_from_json,
    unit_to_json,
)
from app.services.matching.validator import ResultValidator
from tests.factories import make_rooms

ROOMS = make_rooms("男", [1, 2, 3], 20, 10, 4) + make_rooms("女", [4, 5, 6], 20, 10, 4, 10000, 10000)
UNIFORM = AnswerDistribution.uniform(range(1, 12))


def test_same_seed_same_dataset():
    a = StudentDataSimulator().generate(SimulationSpec(seed=9), ROOMS, UNIFORM)
    b = StudentDataSimulator().generate(SimulationSpec(seed=9), ROOMS, UNIFORM)
    c = StudentDataSimulator().generate(SimulationSpec(seed=10), ROOMS, UNIFORM)
    assert a == b and a != c


def test_auto_size_fills_beds_and_engine_runs_clean():
    units = StudentDataSimulator().generate(SimulationSpec(seed=3, fill_ratio=1.0), ROOMS, UNIFORM)
    beds = sum(r.capacity for r in ROOMS)
    assert sum(u.size for u in units) == beds
    out = MatchingEngine().run(units, ROOMS)
    assert ResultValidator().validate(out.assignments, units, ROOMS) == []


def test_generated_answers_are_valid_options():
    units = StudentDataSimulator().generate(SimulationSpec(seed=4, male_count=50, female_count=50), ROOMS, UNIFORM)
    for u in units:
        assert all(v in LIFESTYLE_OPTIONS[f] for f, v in zip(LIFESTYLE_FIELDS, u.lifestyle))
        assert len(set(u.preferences)) == 3 and 1 <= len(u.interests) <= 5
        assert len(set(u.student_ids)) == u.size


def test_team_heavy_spec_stays_feasible():
    spec = SimulationSpec(seed=5, fill_ratio=1.0, team_size_weights={"4": 100})
    units = StudentDataSimulator().generate(spec, ROOMS, UNIFORM)
    assert sum(1 for u in units if u.size == 4 and u.gender == "男") <= 20 * 3   # 不超過 4 人房數
    MatchingEngine().run(units, ROOMS)                                           # 不會拋 InfeasibleError


def test_too_many_students_rejected():
    with pytest.raises(SimulationError):
        StudentDataSimulator().generate(SimulationSpec(male_count=10_000), ROOMS, UNIFORM)


def test_historical_distribution_is_followed():
    skewed = AnswerDistribution.uniform(range(1, 12))
    skewed.lifestyle["snoring"] = {"是": 1.0, "否": 99.0}
    skewed.interest_priority_ratio = 0.9
    units = StudentDataSimulator().generate(SimulationSpec(seed=6, fill_ratio=1.0), ROOMS, skewed)
    snoring = Counter(u.lifestyle[LIFESTYLE_FIELDS.index("snoring")] for u in units)
    assert snoring["否"] / sum(snoring.values()) > 0.9
    assert summarize(units)["priority"]["興趣為主"] > summarize(units)["priority"]["生活習慣為主"]


def test_json_roundtrip():
    units = StudentDataSimulator().generate(SimulationSpec(seed=7, male_count=20, female_count=0), ROOMS, UNIFORM)
    assert [unit_from_json(unit_to_json(u)) for u in units] == units
