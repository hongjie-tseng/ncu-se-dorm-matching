"""schemas/：Pydantic 欄位格式與必填檢查。"""
import pytest
from pydantic import ValidationError

from app import schemas

LIFE = dict(bedtime_preference="22點前", ac_usage_preference="短時間", preferred_ac_temperature="25–26°C",
            snoring="否", cleaning_frequency="每週", noise_tolerance="是", wake_up_preference="06點前")


def application(**over):
    return {"dorm_preferences": [1, 2, 3], "lifestyle": LIFE, "interest_ids": [1],
            "matching_priority": "興趣為主", "privacy_acknowledged": True, **over}


def test_valid_application():
    assert schemas.ApplicationCreate(**application()).dorm_preferences == [1, 2, 3]


@pytest.mark.parametrize("over", [{"dorm_preferences": [1, 2]}, {"interest_ids": []},
                                  {"matching_priority": "隨便"}, {"lifestyle": {}}])
def test_invalid_application(over):
    with pytest.raises(ValidationError):
        schemas.ApplicationCreate(**application(**over))


@pytest.mark.parametrize("members", [[], ["1", "2", "3", "4"]])
def test_team_size_limit(members):
    with pytest.raises(ValidationError):
        schemas.TeamCreate(member_student_ids=members)


def test_room_capacity_only_1_2_4():
    with pytest.raises(ValidationError):
        schemas.RoomIn(room_number="101", capacity=3)


def test_reason_length_limits():
    with pytest.raises(ValidationError):
        schemas.ReviewIn(approve=False, reason="x" * 101)
    with pytest.raises(ValidationError):
        schemas.SatisfactionIn(satisfied=False, reason="x" * 201)
