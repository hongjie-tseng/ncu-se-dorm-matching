"""12/05 測試回饋的修正項目（測試報告「測試問題.pdf」「DORMATCHING測報1205.pdf」與追加需求）。"""
from datetime import datetime, timedelta, timezone

from tests.integration.conftest import YEAR, application_body, approve_all, set_schedule, submit_application


def _publish(as_admin, body=None) -> int:
    batch_id = as_admin.post("/admin/matching", body).json()["batch_id"]
    assert as_admin.post(f"/admin/matching/{batch_id}/publish").status_code == 200
    return batch_id


def test_auto_approve_pending_at_deadline(as_student, as_admin):
    """TC_7.0-3 審核：住宿申請截止時，仍待審核的申請由系統自動核准；截止後不能再審核"""
    app = submit_application(as_student("115000001"))
    set_schedule(as_admin, "closed")
    r = as_admin.post(f"/admin/applications/{app['application_id']}/review", {"approve": False, "reason": "x"})
    assert r.status_code == 403 and r.json()["code"] == "REVIEW_CLOSED"
    pre = as_admin.get("/admin/matching/preflight").json()
    assert pre["ok"] is True and pre["pending_reviews"] == 1 and pre["auto_approve_on_start"] is True

    batch_id = as_admin.post("/admin/matching").json()["batch_id"]
    assert as_admin.get(f"/admin/matching/{batch_id}").json()["execution_status"] == "待公布"
    reviewed = as_admin.get("/admin/applications").json()[0]
    assert reviewed["review_status"] == "核准" and reviewed["reviewed_by_admin"] == "SYSTEM"
    notes = as_student("115000001").get("/notifications").json()
    assert any("自動核准" in n["content"] for n in notes)


def test_formal_matching_choose_version(as_student, as_admin, as_dev):
    """TC_7.0-4 正式媒合：管理員可選擇適用本學年度的版本；其他學年度的版本不能選"""
    v1 = as_admin.get("/admin/matching/preflight").json()["versions"][0]
    assert as_dev.post("/dev/versions", {"version_code": f"v{YEAR}.2", "target_academic_year": YEAR,
                                         "parameters": v1["parameters"]}).status_code == 201
    other = as_dev.post("/dev/versions", {"version_code": f"v{YEAR + 1}.1", "target_academic_year": YEAR + 1,
                                          "parameters": v1["parameters"]}).json()
    pre = as_admin.get("/admin/matching/preflight").json()
    assert [v["version_code"] for v in pre["versions"]] == [f"v{YEAR}.2", f"v{YEAR}.1"]

    submit_application(as_student("115000001"))
    approve_all(as_admin)
    set_schedule(as_admin, "closed")
    r = as_admin.post("/admin/matching", {"version_id": other["version_id"]})
    assert r.status_code == 400 and r.json()["code"] == "VERSION_YEAR"
    batch_id = as_admin.post("/admin/matching", {"version_id": v1["version_id"]}).json()["batch_id"]
    assert as_admin.get(f"/admin/matching/{batch_id}").json()["version_code"] == f"v{YEAR}.1"


def test_schedule_team_initiate_not_before_open(as_admin):
    """TC_7.0-5 期程：發起組隊截止不可早於住宿申請開放"""
    s = as_admin.get("/admin/schedule").json()
    body = {k: s[k] for k in ("team_initiate_deadline", "team_reply_deadline", "application_open_at",
                              "application_deadline", "allocation_confirm_deadline")}
    body["application_open_at"], body["team_initiate_deadline"] = body["team_initiate_deadline"], body["application_open_at"]
    r = as_admin.put("/admin/schedule", body)
    assert r.status_code == 400 and "組隊發起期限不可早於住宿申請開放時間" in r.json()["details"]["errors"]


def test_room_with_students_cannot_be_disabled(as_student, as_admin):
    """TC_6.0-1 房間：有學生入住的房間不能改為維修或停用；房間列表回傳入住人數"""
    submit_application(as_student("115000001"))
    approve_all(as_admin)
    set_schedule(as_admin, "closed")
    _publish(as_admin)
    result = as_student("115000001").get("/results/mine").json()
    rooms = as_admin.get(f"/admin/dormitories/{result['dormitory_id']}/rooms").json()
    room = next(r for r in rooms if r["room_number"] == result["room_number"])
    assert room["occupied"] == 1
    r = as_admin.patch(f"/admin/rooms/{room['room_id']}", params={"status": "維修"})
    assert r.status_code == 409 and r.json()["code"] == "ROOM_OCCUPIED"
    empty = next(r for r in rooms if r["occupied"] == 0 and r["room_status"] == "可用")
    assert as_admin.patch(f"/admin/rooms/{empty['room_id']}", params={"status": "維修"}).status_code == 200


def test_forfeit_can_rate_and_unfilled_count(as_student, as_admin):
    """TC_4.0-2 滿意度：放棄床位也能填寫；未填寫人數 = 參與學生數 − 已填寫數"""
    for sid in ("115000001", "115000003", "115000005"):
        submit_application(as_student(sid))
    approve_all(as_admin)
    set_schedule(as_admin, "closed")
    _publish(as_admin)
    stats = as_admin.get("/stats/satisfaction").json()
    assert stats["participants"] == 3 and stats["counts"]["未填寫"] == 3

    s = as_student("115000003")
    assert s.post("/results/mine/satisfaction", {"satisfied": True}).json()["code"] == "NOT_DECIDED"
    s.post("/results/mine/forfeit")
    assert s.get("/results/mine").json()["can_rate"] is True
    assert s.post("/results/mine/satisfaction", {"satisfied": False, "reason": "想住家裡"}).status_code == 200
    stats = as_admin.get("/stats/satisfaction").json()
    assert stats["counts"] == {"滿意": 0, "不滿意": 1, "未填寫": 2}


def test_roommates_show_name_department_bed(as_student, as_admin):
    """TC_4.0-3 分配結果：室友顯示姓名、系所、年級與床號，不顯示學號"""
    for sid in ("115000001", "115000003"):
        submit_application(as_student(sid))
    approve_all(as_admin)
    set_schedule(as_admin, "closed")
    _publish(as_admin)
    me = as_student("115000001").get("/results/mine").json()
    mate = me["roommates"][0]
    other = as_student("115000003").get("/me").json()
    assert mate["display_name"] == other["name"] and mate["department"] == other["department"]
    assert mate["year_level"] == other["year_level"] and mate["bed_number"] != me["bed_number"]
    assert "115000003" not in str(mate)


def test_team_candidate_lookup_and_reply_notice(as_student):
    """TC_3.0-4 組隊：輸入學號立即顯示姓名、系所、年級；成員同意的通知顯示姓名"""
    leader = as_student("115000001")
    r = leader.get("/teams/candidates/115000003")
    member = as_student("115000003").get("/me").json()
    assert r.status_code == 200 and r.json()["name"] == member["name"]
    assert r.json()["department"] == member["department"]
    bad = leader.get("/teams/candidates/115000002")
    assert bad.status_code == 400 and "性別" in bad.json()["message"]

    team = leader.post("/teams", {"member_student_ids": ["115000003", "115000005"]}).json()
    assert team["members"][0]["brief"]
    as_student("115000003").post(f"/teams/{team['team_application_id']}/reply", {"accept": True})
    note = leader.get("/notifications").json()[0]
    assert note["title"] == f"{member['name']} 已同意組隊" and "115000003" not in note["content"]


def test_test_run_has_random_baseline(as_student, as_admin, as_dev):
    """TC_8.0-1 測試媒合：品質報告附上隨機分配對照組（固定種子，結果可重現）"""
    for sid in ("115000001", "115000003", "115000002", "115000004", "115000005"):
        submit_application(as_student(sid))
    approve_all(as_admin)
    assert as_dev.post("/dev/test-runs", {"academic_year": YEAR}).status_code == 202
    batch = as_dev.get("/dev/batches", params={"mode": "test"}).json()[0]
    base = batch["quality_report"]["random_baseline"]
    assert base["runs"] == 20 and 0 <= base["first_choice_rate"] <= 1 and "avg_compatibility" in base


def test_admin_years_and_past_schedule_readonly(as_admin):
    """TC_7.0-6 學年度切換：列出學年度；過去年度的期程不能修改"""
    years = as_admin.get("/admin/years").json()
    assert any(y["academic_year"] == YEAR and y["is_current"] for y in years)
    s = as_admin.get("/admin/schedule").json()
    body = {k: s[k] for k in ("team_initiate_deadline", "team_reply_deadline", "application_open_at",
                              "application_deadline", "allocation_confirm_deadline")}
    assert as_admin.put("/admin/schedule", body, params={"year": YEAR - 1}).json()["code"] == "PAST_YEAR"
    assert as_admin.put("/admin/schedule", body, params={"year": YEAR + 1}).status_code == 200
    assert any(y["academic_year"] == YEAR + 1 for y in as_admin.get("/admin/years").json())


def test_member_sees_team_questionnaire(as_student):
    """TC_3.0-5 組隊申請：隊長送出後，組員與隊長都能回看生活習慣與興趣"""
    leader, member = as_student("115000001"), as_student("115000003")
    team = leader.post("/teams", {"member_student_ids": ["115000003"]}).json()
    assert member.post(f"/teams/{team['team_application_id']}/reply", {"accept": True}).status_code == 200
    submit_application(leader)
    for s in (leader, member):
        app = s.get("/applications/mine").json()[0]
        assert app["kind"] == "組隊" and app["lifestyle"] and len(app["interests"]) == 3


def test_application_period_in_taiwan_time(as_student, as_admin):
    """TC_2.0-5 住宿申請：不在申請期間時，提示的申請期間以台灣時間（UTC+8）顯示"""
    s = as_student("115000001")
    body = application_body(s)
    t = (datetime.now(timezone.utc) + timedelta(days=3)).replace(hour=16, minute=0, second=0, microsecond=0)
    sch = {"application_open_at": t, "team_initiate_deadline": t + timedelta(days=1),
           "team_reply_deadline": t + timedelta(days=2), "application_deadline": t + timedelta(days=4, minutes=6),
           "allocation_confirm_deadline": t + timedelta(days=10)}
    assert as_admin.put("/admin/schedule", {k: v.isoformat() for k, v in sch.items()}).status_code == 200
    r = s.post("/applications", body)
    tw = lambda d: (d + timedelta(hours=8)).strftime("%Y/%m/%d %H:%M")  # noqa: E731
    assert r.status_code == 403 and r.json()["code"] == "NOT_IN_PERIOD"
    assert r.json()["hint"] == f"申請期間：{tw(t)} ～ {tw(sch['application_deadline'])}"
    assert tw(t).endswith("00:00")
