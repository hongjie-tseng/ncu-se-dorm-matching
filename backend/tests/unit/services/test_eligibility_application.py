"""services/：申請資格判斷、申請表單驗證、資源擁有者檢查（Mock Repository）。"""
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.core.errors import BusinessError, Conflict, Forbidden, NotFound
from app.services.application_service import ApplicationService
from app.services.eligibility_service import EligibilityService


def eligibility(active_app=None, team=None, team_app=None):
    s = EligibilityService(MagicMock(), MagicMock())
    s.apps, s.teams, s.students = MagicMock(), MagicMock(), MagicMock()
    s.apps.find_active_by_applicant.return_value = active_app
    s.apps.find_active_by_team.return_value = team_app
    s.teams.find_active_team_of.return_value = team
    return s


def team(status="已成立", leader="a"):
    return SimpleNamespace(team_status=status, initiator_student_id=leader, team_application_id=1)


def test_individual_applicant():
    assert eligibility().applicant_role("a", 115) == ("個人", None)


def test_team_leader_applicant():
    t = team()
    assert eligibility(team=t).applicant_role("a", 115) == ("組隊", t)


@pytest.mark.parametrize("kw,code", [
    ({"active_app": object()}, "ALREADY_APPLIED"), ({"team": team("待成員確認")}, "TEAM_PENDING"),
    ({"team": team(leader="b")}, "NOT_TEAM_LEADER"), ({"team": team(), "team_app": object()}, "TEAM_ALREADY_APPLIED")])
def test_cannot_apply(kw, code):
    with pytest.raises((Conflict, Forbidden)) as e:
        eligibility(**kw).applicant_role("a", 115)
    assert e.value.code == code


def test_not_enrolled_rejected():
    s = eligibility()
    s.registrar.get_enrollment.return_value = SimpleNamespace(enrollment_status="畢業")
    with pytest.raises(Forbidden) as e:
        s.ensure_enrolled("G15000001")
    assert e.value.code == "NOT_ENROLLED"
    s.students.upsert.assert_not_called()


def app_service():
    s = ApplicationService(MagicMock())
    s.apps, s.teams, s.dorms, s.interests = MagicMock(), MagicMock(), MagicMock(), MagicMock()
    s.dorms.list.return_value = [SimpleNamespace(dormitory_id=i, dormitory_name=f"D{i}") for i in (1, 2, 3)]
    s.interests.all_ids.return_value = set(range(1, 12))
    return s


def form(**over):
    life = SimpleNamespace(bedtime_preference="22點前", ac_usage_preference="短時間",
                           preferred_ac_temperature="25–26°C", snoring="否", cleaning_frequency="每週",
                           noise_tolerance="是", wake_up_preference="06點前")
    return SimpleNamespace(**{"dorm_preferences": [1, 2, 3], "lifestyle": life, "interest_ids": [1],
                              "matching_priority": "興趣為主", **over})


def test_valid_form():
    app_service().validate_form(form(), "男")


@pytest.mark.parametrize("over,field", [({"dorm_preferences": [1, 1, 2]}, "dorm_preferences"),
                                        ({"dorm_preferences": [1, 2, 9]}, "dorm_preferences"),
                                        ({"interest_ids": [99]}, "interest_ids"),
                                        ({"interest_ids": []}, "interest_ids")])
def test_invalid_form(over, field):
    with pytest.raises(BusinessError) as e:
        app_service().validate_form(form(**over), "男")
    assert field in e.value.details


def test_owner_check():
    s = app_service()
    s.apps.get.return_value = SimpleNamespace(application_student_id="a", team_application_id=None)
    assert s.get_owned("a", 1)
    with pytest.raises(Forbidden):
        s.get_owned("b", 1)
    s.apps.get.return_value = None
    with pytest.raises(NotFound):
        s.get_owned("a", 1)
