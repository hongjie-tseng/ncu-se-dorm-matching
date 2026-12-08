"""隨機分配對照組：先補滿 4 人房、隨機挑人；守硬性限制、可重現、床位緊時（90%～100%）也分得完。"""
import pytest

from app.services.matching.baseline import random_baseline, random_groups
from app.services.matching.engine import BedAssigner, EngineParams
from app.services.matching.simulator import AnswerDistribution, SimulationSpec, StudentDataSimulator
from app.services.matching.validator import ResultValidator
from tests.factories import make_rooms

ROOMS = make_rooms("男", [1, 2, 3], 20, 10, 4) + make_rooms("女", [4, 5, 6], 20, 10, 4, 10000, 10000)
UNIFORM = AnswerDistribution.uniform(range(1, 12))


def _units(seed, fill_ratio):
    return StudentDataSimulator().generate(SimulationSpec(seed=seed, fill_ratio=fill_ratio), ROOMS, UNIFORM)


@pytest.mark.parametrize("fill_ratio", [0.5, 0.9, 1.0])
@pytest.mark.parametrize("seed", [1, 2, 3])
def test_random_allocation_respects_hard_constraints(seed, fill_ratio):
    units = _units(seed, fill_ratio)
    groups = random_groups(units, ROOMS, seed=seed)
    assignments = BedAssigner().assign(groups)
    assert ResultValidator().validate(assignments, units, ROOMS) == []
    assert len(assignments) == sum(u.size for u in units)


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_fills_four_person_rooms_first(seed):
    units = _units(seed, 0.9)
    groups = random_groups(units, ROOMS, seed=seed)
    for gender in ("男", "女"):
        used = {g.room.room_id for g in groups if g.room.gender == gender}
        fours = {r.room_id for r in ROOMS if r.gender == gender and r.capacity == 4}
        if any(g.room.capacity < 4 for g in groups if g.room.gender == gender):
            assert fours <= used                     # 用到 2／1 人房前，4 人房已全部使用
    # 一間補滿才換下一間：未滿的房間很少（只有挑不到放得下的人時才會留空）
    assert sum(1 for g in groups if g.vacancy) <= 6


def test_same_seed_same_result_and_baseline_averages():
    units = _units(5, 0.9)
    a = [[u.unit_id for u in g.units] for g in random_groups(units, ROOMS, seed=7)]
    b = [[u.unit_id for u in g.units] for g in random_groups(units, ROOMS, seed=7)]
    assert a == b
    rep = random_baseline(units, ROOMS, EngineParams(), runs=3)
    assert rep["runs"] == 3 and 0 <= rep["first_choice_rate"] <= 1
