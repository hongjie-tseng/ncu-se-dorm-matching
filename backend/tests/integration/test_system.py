"""系統層與極端情境：併發送出、Token、跨帳號存取、背景期限掃描。"""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from sqlalchemy import text

from app.core.database import session_scope
from app.services import deadline_scan
from tests.integration.conftest import application_body, set_schedule, submit_application


def parallel(*calls):
    gate = Barrier(len(calls))

    def run(call):
        gate.wait()
        return call()

    with ThreadPoolExecutor(len(calls)) as pool:
        return list(pool.map(run, calls))


def test_concurrent_submit_creates_only_one(as_student):
    """TC_2.0-5 併發：同一學生同時送出 8 次申請，只有 1 筆成立"""
    s = as_student("115000001")
    body = application_body(s)
    codes = sorted(r.status_code for r in parallel(*[lambda: s.post("/applications", body)] * 8))
    assert codes == [201] + [409] * 7, codes
    with session_scope() as db:
        assert db.execute(text("SELECT count(*) FROM dorm_application")).scalar_one() == 1


def test_concurrent_invite_same_member(as_student):
    """TC_3.0-5 併發：兩位隊長同時邀請同一位同學，只有一隊成立邀請"""
    a, b = as_student("115000001"), as_student("115000003")
    as_student("115000005")
    body = {"member_student_ids": ["115000005"]}
    codes = sorted(r.status_code for r in parallel(lambda: a.post("/teams", body), lambda: b.post("/teams", body)))
    assert codes == [201, 400], codes


def test_cannot_read_other_application(as_student):
    """TC_1.0-5 安全性：不能查看他人的住宿申請"""
    app = submit_application(as_student("115000001"))
    r = as_student("115000003").get(f"/applications/{app['application_id']}")
    assert r.status_code == 403 and r.json()["code"] == "NOT_OWNER"


def test_forged_token(anon):
    """TC_1.0-6 安全性：偽造的 Token 回 401"""
    anon.headers = {"Authorization": "Bearer eyJhbGciOiJub25lIn0.eyJzdWIiOiJhZG1pbiIsInJvbGUiOiLlrr/oiI3nrqHnkIblk6EifQ."}
    assert anon.get("/admin/applications").status_code == 401


def test_privacy_must_be_acknowledged(as_student):
    """TC_2.0-6 規則：未同意室友資料告知不能送出"""
    s = as_student("115000001")
    r = s.post("/applications", {**application_body(s), "privacy_acknowledged": False})
    assert r.status_code == 400 and r.json()["code"] == "PRIVACY_NOT_ACK"


def test_deadline_scan_cancels_teams(as_student, as_admin):
    """TC_3.0-6 排程：回覆截止後未回覆的隊伍由背景掃描作廢"""
    as_student("115000001").post("/teams", {"member_student_ids": ["115000003"]})
    set_schedule(as_admin, "closed")
    deadline_scan.scan_deadlines()
    team = as_student("115000001").get("/teams/mine").json()[0]
    assert team["team_status"] == "已取消"
    assert team["members"][0]["decision"] == "不同意"
