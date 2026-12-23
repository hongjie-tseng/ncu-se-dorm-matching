"""services/：組隊狀態機（Mock Session 與 Repository）。"""
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.core.errors import BusinessError, Conflict, Forbidden
from app.services.team_service import TeamService


def service():
    s = TeamService(MagicMock())
    s.oplog = MagicMock()
    return s


def team(*decisions, status="待成員確認"):
    members = [SimpleNamespace(student_id=f"m{i}", participation_decision=d, response_time=None)
               for i, d in enumerate(decisions)]
    return SimpleNamespace(team_status=status, members=members, academic_year=115,
                           team_application_id=1, initiator_student_id="leader")


@pytest.mark.parametrize("ids", [[], ["a", "b", "c", "d"], ["a", "a"], ["leader"]])
def test_member_list_rules(ids):
    with pytest.raises(BusinessError):
        TeamService.validate_member_list("leader", ids)


def test_member_list_is_trimmed():
    assert TeamService.validate_member_list("leader", [" a ", "b"]) == ["a", "b"]


def test_last_accept_forms_team():
    out = service().record_reply(team("同意", "待確認"), "m1", True, "學生")
    assert out.new_status == "已成立" and out.changed


def test_partial_accept_stays_pending():
    out = service().record_reply(team("待確認", "待確認"), "m0", True, "學生")
    assert out.new_status == "待成員確認" and not out.changed


def test_reject_cancels_and_unanswered_become_reject():
    t = team("待確認", "待確認")
    assert service().record_reply(t, "m0", False, "學生").new_status == "已取消"
    assert [m.participation_decision for m in t.members] == ["不同意", "不同意"]


def test_non_member_cannot_reply():
    with pytest.raises(Forbidden):
        service().record_reply(team("待確認"), "stranger", True, "學生")


@pytest.mark.parametrize("t", [team("待確認", status="已取消"), team("同意")])
def test_cannot_reply_twice_or_after_closed(t):
    with pytest.raises(Conflict):
        service().record_reply(t, "m0", True, "學生")
