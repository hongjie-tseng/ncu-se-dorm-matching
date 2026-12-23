"""CRUD：直接對真實 PostgreSQL 驗證新增、查詢、修改，以及資料庫層的約束。"""
import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.core.database import session_scope
from tests.integration.conftest import submit_application


def count(table: str) -> int:
    with session_scope() as db:
        return db.execute(text(f"SELECT count(*) FROM {table}")).scalar_one()


def test_dormitory_create_read_update(as_admin):
    """TC_6.0-2 宿舍：新增、查詢、修改"""
    r = as_admin.post("/admin/dormitories", {"dormitory_name": "男四舍", "gender_policy": "男", "total_floors": 3})
    assert r.status_code == 201
    did = r.json()["dormitory_id"]
    assert any(d["dormitory_id"] == did for d in as_admin.get("/admin/dormitories").json())
    r = as_admin.patch(f"/admin/dormitories/{did}", {"total_floors": 6, "description": "整修完成"})
    assert r.json()["total_floors"] == 6 and r.json()["description"] == "整修完成"
    dup = as_admin.post("/admin/dormitories", {"dormitory_name": "男四舍", "gender_policy": "男", "total_floors": 3})
    assert dup.status_code == 409 and dup.json()["code"] == "DUP_NAME"


def test_room_create_builds_beds(as_admin):
    """TC_6.0-3 房間：新增 4 人房自動建立 4 張床"""
    did = as_admin.get("/admin/dormitories").json()[0]["dormitory_id"]
    before = count("bed")
    r = as_admin.post(f"/admin/dormitories/{did}/rooms", {"room_number": "601", "capacity": 4})
    assert r.status_code == 201 and count("bed") == before + 4


def test_application_writes_all_tables(as_student):
    """TC_2.0-4 住宿申請：一次寫入申請、問卷、三筆志願與興趣"""
    submit_application(as_student("115000001"), interests=(1, 3, 6))
    assert [count(t) for t in ("dorm_application", "lifestyle_preference", "dorm_preference", "dorm_interest")] \
        == [1, 1, 3, 3]


def test_notification_read_flag(as_student):
    """TC_5.0-1 通知：查詢後標示已讀，只能標示自己的通知"""
    as_student("115000001").post("/teams", {"member_student_ids": ["115000003"]})
    member = as_student("115000003")
    nid = member.get("/notifications").json()[0]["notification_id"]
    assert as_student("115000005").post(f"/notifications/{nid}/read").json()["updated"] == 0
    member = as_student("115000003")
    assert member.post(f"/notifications/{nid}/read").json()["updated"] == 1
    assert member.get("/notifications").json()[0]["is_read"] is True


@pytest.mark.parametrize("sql", ["UPDATE operation_log SET result_status = '失敗'", "DELETE FROM operation_log"])
def test_operation_log_cannot_be_changed(as_student, sql):
    """TC_7.0-7 操作紀錄：資料庫 trigger 拒絕修改與刪除"""
    as_student("115000001").post("/teams", {"member_student_ids": ["115000003"]})
    assert count("operation_log") == 1
    with pytest.raises(DBAPIError):
        with session_scope() as db:
            db.execute(text(sql))
    assert count("operation_log") == 1
