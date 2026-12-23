"""交易回復與 sim schema 隔離：以故意注入的失敗確認不會留下半套資料。"""
import pytest
from sqlalchemy import text

from app.core.database import session_scope
from app.services.common import NotificationService
from app.services.matching.validator import ResultValidator, Violation
from tests.integration.conftest import YEAR, approve_all, set_schedule, submit_application


def scalar(sql):
    with session_scope() as db:
        return db.execute(text(sql)).scalar_one()


def boom(*args, **kwargs):
    raise RuntimeError("注入的失敗")


def four_applications(as_student):
    for sid in ("115000001", "115000003", "115000002", "115000004"):
        submit_application(as_student(sid))


def test_review_rolls_back_when_notification_fails(as_student, as_admin, monkeypatch):
    """TC_7.0-8 交易回復：審核後發通知失敗，審核狀態與操作紀錄一併回復"""
    app = submit_application(as_student("115000001"))
    before = scalar("SELECT count(*) FROM operation_log")
    monkeypatch.setattr(NotificationService, "review_result", boom)
    with pytest.raises(Exception):
        as_admin.post(f"/admin/applications/{app['application_id']}/review", {"approve": True})
    assert scalar("SELECT review_status FROM dorm_application") == "待審核"
    assert scalar("SELECT count(*) FROM operation_log") == before


def test_team_submit_rolls_back_when_notification_fails(as_student, monkeypatch):
    """TC_2.0-7 交易回復：組隊申請寫入後發通知失敗，申請、問卷、志願都不留下"""
    leader, member = as_student("115000001"), as_student("115000003")
    team_id = leader.post("/teams", {"member_student_ids": ["115000003"]}).json()["team_application_id"]
    assert member.post(f"/teams/{team_id}/reply", {"accept": True}).status_code == 200
    from tests.integration.conftest import application_body
    body = application_body(leader)
    monkeypatch.setattr(NotificationService, "application_submitted", boom)
    with pytest.raises(Exception):
        leader.post("/applications", body)
    for table in ("dorm_application", "lifestyle_preference", "dorm_preference", "dorm_interest"):
        assert scalar(f"SELECT count(*) FROM {table}") == 0, table


def test_invalid_matching_result_is_not_written(as_student, as_admin, monkeypatch):
    """TC_7.0-9 交易回復：結果驗證不通過時批次記為失敗，不寫入任何分配結果"""
    four_applications(as_student)
    approve_all(as_admin)
    set_schedule(as_admin, "closed")
    monkeypatch.setattr(ResultValidator, "validate", lambda *a: [Violation("隊伍同房", "注入的違規")])
    batch_id = as_admin.post("/admin/matching").json()["batch_id"]
    batch = as_admin.get(f"/admin/matching/{batch_id}").json()
    assert batch["execution_status"] == "失敗" and "隊伍同房" in batch["error_log"]
    assert scalar("SELECT count(*) FROM public.matching_result") == 0


def test_test_run_writes_only_sim_schema(as_student, as_admin, as_dev):
    """TC_8.0-2 隔離：測試媒合只寫 sim schema，正式批次、結果與通知不受影響"""
    four_applications(as_student)
    approve_all(as_admin)
    notes = scalar("SELECT count(*) FROM notification")
    assert as_dev.post("/dev/test-runs", {"academic_year": YEAR}).status_code == 202
    assert scalar("SELECT count(*) FROM sim.matching_batch") == 1
    assert scalar("SELECT count(*) FROM sim.matching_result") == 4
    assert scalar("SELECT count(*) FROM public.matching_batch") == 0
    assert scalar("SELECT count(*) FROM public.matching_result") == 0
    assert scalar("SELECT count(*) FROM notification") == notes
