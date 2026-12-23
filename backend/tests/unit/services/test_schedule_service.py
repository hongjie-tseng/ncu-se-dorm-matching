"""services/：期程判斷與期程設定的合理性檢查（Mock Repository）。"""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.core.errors import BusinessError, Forbidden
from app.services.schedule_service import Phase, ScheduleService

T0 = datetime(2026, 9, 1, tzinfo=timezone.utc)
day = lambda n: T0 + timedelta(days=n)  # noqa: E731
VALUES = dict(application_open_at=day(0), team_initiate_deadline=day(3), team_reply_deadline=day(5),
              application_deadline=day(10), allocation_confirm_deadline=day(30))


def service(dl=None):
    s = ScheduleService(MagicMock())
    s.repo, s.batches, s.oplog = MagicMock(), MagicMock(), MagicMock()
    s.repo.get.return_value = dl
    s.batches.published.return_value = None
    return s


@pytest.mark.parametrize("phase,offset,expected", [
    (Phase.APPLICATION, -1, False), (Phase.APPLICATION, 0, True), (Phase.APPLICATION, 10, True),
    (Phase.APPLICATION, 11, False), (Phase.TEAM_INITIATE, 3, True), (Phase.TEAM_INITIATE, 4, False),
    (Phase.CONFIRM, 30, True), (Phase.AFTER_CONFIRM, 31, True)])
def test_phase_boundaries(phase, offset, expected):
    assert service(SimpleNamespace(**VALUES)).in_phase(115, phase, at=day(offset)) is expected


def test_missing_schedule():
    with pytest.raises(BusinessError) as e:
        service(None).get(115)
    assert e.value.code == "NO_SCHEDULE"


def test_ensure_phase_raises_outside_period():
    past = {k: v - timedelta(days=3650) for k, v in VALUES.items()}
    with pytest.raises(Forbidden) as e:
        service(SimpleNamespace(**past)).ensure_phase(115, Phase.APPLICATION)
    assert e.value.code == "NOT_IN_PERIOD"


@pytest.mark.parametrize("over", [
    {"team_initiate_deadline": day(-1)}, {"team_reply_deadline": day(2)}, {"application_deadline": day(4)},
    {"allocation_confirm_deadline": day(9)}])
def test_unreasonable_schedule_rejected(over):
    with pytest.raises(BusinessError) as e:
        service().set_schedule(115, "admin", {**VALUES, **over})
    assert e.value.code == "INVALID_SCHEDULE" and e.value.details["errors"]
