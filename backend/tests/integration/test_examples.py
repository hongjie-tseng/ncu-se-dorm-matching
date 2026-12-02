"""整合測試範例：直接呼叫 API，驗證業務規則（每個測試前資料庫都會重建，見 conftest.py）。

寫新測試的慣例：
- 檔名 test_<模組>.py，例如 test_team.py。
- docstring 第一行寫測試個案編號與名稱：TC_<模組>.0-<n> <名稱>，F 測試報告直接引用。
- 以 as_student("學號")、as_admin、as_dev 取得已登入的 Api；回傳的是 httpx Response。
- 學號尾數奇數為男、偶數為女；115000001～115000300 都可以登入（密碼見 backend/.env）。
"""
from tests.integration.conftest import application_body, approve_all, set_schedule, submit_application


# ---------------------------------------------------------------- 1.0 使用者與身分
def test_login_success(anon):
    """TC_1.0-1 登入：學號與正確密碼可以登入，回傳角色與姓名"""
    r = anon.c.post("/api/auth/login", json={"account": "115000001", "password": "student123"})
    assert r.status_code == 200
    assert r.json()["role"] == "學生" and r.json()["name"]


def test_login_wrong_password(anon):
    """TC_1.0-2 登入：密碼錯誤回傳 BAD_CREDENTIALS"""
    r = anon.c.post("/api/auth/login", json={"account": "115000001", "password": "wrong"})
    assert r.status_code == 400 and r.json()["code"] == "BAD_CREDENTIALS"


def test_login_graduated_rejected(anon):
    """TC_1.0-3 登入：已畢業（G 開頭）學號不得使用系統"""
    r = anon.c.post("/api/auth/login", json={"account": "G15000001", "password": "student123"})
    assert r.status_code == 403 and r.json()["code"] == "NOT_ENROLLED"


def test_role_permission(as_student, anon):
    """TC_1.0-4 權限：學生不能呼叫管理員 API；未登入回 401"""
    assert as_student("115000001").get("/admin/applications").status_code == 403
    assert anon.get("/results/mine").status_code == 401


# ---------------------------------------------------------------- 2.0 住宿申請
def test_apply_success(as_student):
    """TC_2.0-1 個人申請：填寫完整後送出，狀態為待審核"""
    app = submit_application(as_student("115000001"))
    assert app["review_status"] == "待審核" and app["kind"] == "個人"
    assert [p["preference_rank"] for p in app["preferences"]] == [1, 2, 3]


def test_apply_duplicate_preferences(as_student):
    """TC_2.0-2 個人申請：三個志願重複時拒絕（INVALID_FORM）"""
    s = as_student("115000001")
    body = application_body(s)
    body["dorm_preferences"] = [body["dorm_preferences"][0]] * 3
    r = s.post("/applications", body)
    assert r.status_code == 400 and r.json()["code"] == "INVALID_FORM"
    assert "dorm_preferences" in r.json()["details"]


def test_apply_twice_rejected(as_student):
    """TC_2.0-3 個人申請：同一學年度不可重複申請"""
    s = as_student("115000001")
    body = application_body(s)
    assert s.post("/applications", body).status_code == 201
    r = s.post("/applications", body)
    assert r.status_code == 409 and r.json()["code"] == "ALREADY_APPLIED"


# ---------------------------------------------------------------- 3.0 組隊
def test_team_reject_cancels(as_student):
    """TC_3.0-1 組隊：任一成員拒絕，整隊取消"""
    team = as_student("115000001").post("/teams", {"member_student_ids": ["115000003", "115000005"]}).json()
    r = as_student("115000003").post(f"/teams/{team['team_application_id']}/reply", {"accept": False})
    assert r.status_code == 200 and r.json()["team_status"] == "已取消"


def test_team_all_accept_formed(as_student):
    """TC_3.0-2 組隊：全員同意後隊伍成立，只有隊長能送出申請"""
    team = as_student("115000001").post("/teams", {"member_student_ids": ["115000003"]}).json()
    r = as_student("115000003").post(f"/teams/{team['team_application_id']}/reply", {"accept": True})
    assert r.json()["team_status"] == "已成立"
    member = as_student("115000003")
    assert member.get("/applications/eligibility").json()["code"] == "NOT_TEAM_LEADER"
    app = submit_application(as_student("115000001"))
    assert app["kind"] == "組隊" and app["team_size"] == 2


def test_team_gender_mismatch(as_student):
    """TC_3.0-3 組隊：成員性別須與隊長相同（尾數 1 為男、2 為女）"""
    r = as_student("115000001").post("/teams", {"member_student_ids": ["115000002"]})
    assert r.status_code == 400 and r.json()["code"] == "MEMBER_INELIGIBLE"
    assert "115000002" in r.json()["details"]


# ---------------------------------------------------------------- 7.0 審核與正式媒合 / 4.0 結果確認
def test_reject_requires_reason(as_student, as_admin):
    """TC_7.0-1 審核：駁回必須填寫原因"""
    app = submit_application(as_student("115000001"))
    r = as_admin.post(f"/admin/applications/{app['application_id']}/review", {"approve": False})
    assert r.status_code == 400 and r.json()["code"] == "REASON_REQUIRED"


def test_matching_full_flow(as_student, as_admin):
    """TC_7.0-2 正式媒合：審核完成且申請截止後執行 → 待公布 → 公布 → 學生確認床位；公布後不得重跑"""
    for sid in ("115000001", "115000003", "115000002", "115000004"):
        submit_application(as_student(sid))
    assert as_admin.get("/admin/matching/preflight").json()["ok"] is False    # 申請期間不能媒合
    approve_all(as_admin)
    set_schedule(as_admin, "closed")
    assert as_admin.get("/admin/matching/preflight").json()["ok"] is True

    batch_id = as_admin.post("/admin/matching").json()["batch_id"]
    batch = as_admin.get(f"/admin/matching/{batch_id}").json()
    assert batch["execution_status"] == "待公布", batch["error_log"]
    assert batch["quality_report"]["total_students"] == 4

    assert as_admin.post(f"/admin/matching/{batch_id}/publish").json()["execution_status"] == "已公布"
    assert as_admin.post("/admin/matching").json()["code"] == "PREFLIGHT_FAILED"

    s = as_student("115000001")
    result = s.get("/results/mine").json()
    assert result["dormitory_name"].startswith("男")
    assert s.post("/results/mine/confirm").json()["allocation_status"] == "已確認"


def test_satisfaction_requires_reason(as_student, as_admin):
    """TC_4.0-1 滿意度：選擇不滿意時必須填寫原因"""
    submit_application(as_student("115000001"))
    approve_all(as_admin)
    set_schedule(as_admin, "closed")
    batch_id = as_admin.post("/admin/matching").json()["batch_id"]
    as_admin.post(f"/admin/matching/{batch_id}/publish")
    s = as_student("115000001")
    s.post("/results/mine/confirm")
    r = s.post("/results/mine/satisfaction", {"satisfied": False})
    assert r.status_code == 400 and r.json()["code"] == "REASON_REQUIRED"
    assert s.post("/results/mine/satisfaction", {"satisfied": False, "reason": "作息不同"}).status_code == 200
