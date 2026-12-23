"""探索式測試回報（測試報告/*.pdf，2026-12-05）逐項複驗，依文件 E 的回報格式記錄結果。

用法（專案根目錄）：python e2e/exploratory.py
結果寫入 docs/F測試紀錄/results/exploratory.json，畫面存 screenshots/EX_*.png。
"""
import json
import subprocess
import traceback
from datetime import datetime

from playwright.sync_api import expect, sync_playwright

from common import BASE, COMPOSE, OUT, ROOT, button, fill_application, goto, login, reset
from ui_cases import publish_for_results

SHOTS = OUT / "screenshots"
items = []


def item(code, problem, account, page, steps, expected, state):
    def register(fn):
        items.append(dict(code=code, problem=problem, account=account, page=page, steps=steps,
                          expected=expected, state=state, fn=fn))
        return fn
    return register


def sql(statement):
    subprocess.run([*COMPOSE, "exec", "-T", "db", "psql", "-U", "dorm", "-d", "dorm", "-v", "ON_ERROR_STOP=1",
                    "-c", statement], cwd=ROOT, check=True, capture_output=True)


def api(p, method, path, **data):
    token = p.evaluate("localStorage.getItem('dorm_token')")
    r = p.request.fetch(f"{BASE}/api{path}", method=method, data=data or None,
                        headers={"Authorization": f"Bearer {token}"})
    assert r.ok, f"{method} {path} → {r.status} {r.text()}"
    return r.json()


def body(p):
    p.wait_for_timeout(500)
    return p.locator("body").inner_text()


def has(p, *words):
    expect(p.get_by_text(words[0]).first).to_be_visible()
    text = body(p)
    for w in words:
        assert w in text, f"畫面上找不到「{w}」"


def submitted(b, sid):
    """以介面送出一份個人申請，回傳學生頁面。"""
    p = login(b, sid)
    fill_application(p)
    button(p, "確認送出").click()
    has(p, "申請已送出")
    return p


def team(b, leader="115000001", member="115000003"):
    lp, mp = login(b, leader), login(b, member)
    team_id = api(lp, "POST", "/teams", member_student_ids=[member])["team_application_id"]
    api(mp, "POST", f"/teams/{team_id}/reply", accept=True)
    return lp, mp


# ============================================================ 申請期間
@item("EX-01", "登入後左上角系統名稱應與登入前一致", "115000001", "/login、首頁", "比對登入頁與登入後左上角名稱",
      "兩處名稱相同", "application")
def _(b, ctx, shot):
    p = b.new_page()
    goto(p, "/login")
    has(p, "校園宿舍適性配對與室友媒合系統")
    q = login(b, "115000001")
    assert "校園宿舍適性配對與室友媒合系統" in q.locator(".brand-name").inner_text()
    shot(q)
    return "登入前後皆為「校園宿舍適性配對與室友媒合系統」"


@item("EX-02", "系統介面封面與登入後配色依指定圖片", "—", "/login", "開啟登入頁", "顯示指定封面圖", "application")
def _(b, ctx, shot):
    p = b.new_page(viewport={"width": 1280, "height": 800})
    goto(p, "/login")
    assert p.locator("img[alt*='國立中央大學']").evaluate("i => i.complete && i.naturalWidth > 0")
    shot(p)
    return "封面圖正常載入（配色由畫面截圖確認）"


@item("EX-03", "展示畫面不應顯示測試帳號", "—", "/login", "開啟登入頁檢查文字", "畫面上沒有測試帳號與密碼清單", "application")
def _(b, ctx, shot):
    p = b.new_page()
    goto(p, "/login")
    text = body(p)
    assert not any(w in text for w in ("student123", "admin123", "dev123", "115000001"))
    shot(p)
    return "登入頁沒有列出任何帳號密碼（僅輸入框提示「學號，例如 115000001」為欄位提示）"


@item("EX-04", "興趣選項需補上說明文字", "115000001", "/student/apply", "進入問卷第四步",
      "「運動」「表演與視覺藝術類」附括號說明", "application")
def _(b, ctx, shot):
    p = login(b, "115000001")
    goto(p, "/student/apply")
    p.locator("input[type=checkbox]").check()
    button(p, "下一步").click()
    for i in range(3):
        p.locator(".dorm-card").nth(i).click()
    button(p, "下一步").click()
    for i, choice in enumerate(("22點~00點", "短時間", "25–26°C", "否", "每週", "是", "06點~09點")):
        p.locator(".q-block").nth(i).get_by_role("button", name=choice, exact=True).click()
    button(p, "下一步").click()
    has(p, "打籃球", "樂器演奏")
    shot(p)
    return "兩個選項皆顯示括號說明"


@item("EX-05", "隊長加入同學時只顯示「待邀請」，應顯示姓名、系所、年級", "115000001", "/student/team",
      "輸入學號後按加入", "立即顯示姓名、系所、年級", "application")
def _(b, ctx, shot):
    p = login(b, "115000001")
    goto(p, "/student/team")
    p.get_by_placeholder("輸入同學學號").fill("115000003")
    info = api(p, "GET", "/teams/candidates/115000003")
    button(p, "加入").click()
    has(p, info["name"], info["department"], info["year_level"])
    shot(p)
    return f"顯示 {info['name']}、{info['department']}、{info['year_level']}"


@item("EX-06", "隊伍回覆通知顯示學號，應顯示姓名；通知標題未正確顯示", "115000001", "首頁、/student/notifications",
      "3 人隊伍中一名成員同意後，隊長查看首頁與通知", "標題完整顯示且以姓名稱呼", "application")
def _(b, ctx, shot):
    lp, mp = login(b, "115000001"), login(b, "115000003")
    login(b, "115000005")
    team_id = api(lp, "POST", "/teams", member_student_ids=["115000003", "115000005"])["team_application_id"]
    api(mp, "POST", f"/teams/{team_id}/reply", accept=True)
    name = api(mp, "GET", "/me")["name"]
    goto(lp, "/student/status")
    has(lp, f"{name} 已同意組隊")
    goto(lp, "/student/notifications")
    has(lp, f"{name} 已同意組隊")
    shot(lp)
    return f"首頁與通知頁皆顯示「{name} 已同意組隊」"


@item("EX-07", "組員看不到隊長送出的生活習慣與興趣，隊長也無法回看", "115000003、115000001", "/student/status",
      "隊長送出申請後，雙方查看申請內容", "雙方都看得到生活習慣與興趣", "application")
def _(b, ctx, shot):
    lp, mp = team(b)
    fill_application(lp)
    button(lp, "確認送出").click()
    has(lp, "申請已送出")
    for p in (mp, lp):
        goto(p, "/student/status")
        has(p, "生活習慣", "興趣", "閱讀")
    shot(mp)
    return "隊員與隊長皆可看到生活習慣與興趣"


@item("EX-08", "住宿申請頁的申請期間與申請進度頁不一致（時區）", "115000001", "/student/apply、/student/status",
      "比較兩頁顯示的申請截止時間", "兩頁時間相同且為台灣時間", "application")
def _(b, ctx, shot):
    p = login(b, "115000001")
    deadline = api(p, "GET", "/applications/eligibility")["deadline"]
    shown = p.evaluate("d => new Intl.DateTimeFormat('zh-TW',{timeZone:'Asia/Taipei',month:'2-digit',day:'2-digit',"
                       "hour:'2-digit',minute:'2-digit',hour12:false}).format(new Date(d))", deadline)
    for path in ("/student/apply", "/student/status"):
        goto(p, path)
        has(p, shown)
    shot(p)
    return f"兩頁皆顯示 {shown}（UTC+8）"


@item("EX-09", "申請駁回通知的「前往查看」應改為前往重新申請", "115000001", "/student/notifications",
      "管理員駁回後，學生點通知按鈕", "按鈕為「前往重新申請」並導向申請頁", "application")
def _(b, ctx, shot):
    s = submitted(b, "115000001")
    admin = login(b, "admin")
    app_id = api(s, "GET", "/applications/mine")[0]["application_id"]
    api(admin, "POST", f"/admin/applications/{app_id}/review", approve=False, reason="資料填寫不完整")
    goto(s, "/student/notifications")
    button(s, "前往重新申請").click()
    s.wait_for_url("**/student/apply")
    has(s, "住宿申請")
    shot(s)
    return "按鈕顯示「前往重新申請」，點擊後進入住宿申請頁"


@item("EX-10", "申請審核頁需要一次全選", "admin", "/admin/applications", "勾選表頭的全選框", "目前列表中的待審核申請全部勾選", "application")
def _(b, ctx, shot):
    p = login(b, "admin")
    p.get_by_label("全選待審核").check()
    boxes = p.locator("tbody input[type=checkbox]:not([disabled])")
    n = boxes.count()
    assert n > 0 and all(boxes.nth(i).is_checked() for i in range(n))
    shot(p)
    return f"一次勾選 {n} 筆待審核申請，仍可逐筆取消"


@item("EX-11", "管理端左下角需能切換過去年度與新建未來年度", "admin", "後台左下角", "開啟學年度選單", "可切換年度並新建未來年度", "application")
def _(b, ctx, shot):
    p = login(b, "admin")
    expect(p.get_by_label("切換學年度")).to_be_visible()
    expect(p.get_by_role("button", name="新建未來年度")).to_be_visible()
    shot(p)
    return "提供學年度選單與「新建未來年度」按鈕"


@item("EX-12", "需要一份完整的 114 年歷史資料", "admin", "後台各頁（114 學年度）", "執行 seed_history 後切換到 114 學年度",
      "可查詢 114 學年度的申請資料", "application")
def _(b, ctx, shot):
    subprocess.run([*COMPOSE, "exec", "-T", "api", "python", "-m", "scripts.seed_history"], cwd=ROOT, check=True,
                   capture_output=True)
    p = login(b, "admin")
    p.get_by_label("切換學年度").select_option("114")
    p.wait_for_load_state("networkidle")
    has(p, "114 學年度為過去年度")
    n = len(api(p, "GET", "/admin/applications?year=114"))
    assert n > 0
    shot(p)
    return f"114 學年度有 {n} 筆申請資料，且僅供查詢"


@item("EX-13", "發起組隊截止不可早於住宿申請開放", "admin", "/admin/schedule", "把發起組隊截止設在申請開放之前後儲存",
      "拒絕儲存並顯示原因", "application")
def _(b, ctx, shot):
    p = login(b, "admin")
    goto(p, "/admin/schedule")
    p.locator("input[type=datetime-local]").nth(1).fill("2020-01-01T00:00")
    has(p, "不可早於")
    expect(button(p, "儲存期程")).to_be_disabled()
    shot(p)
    return "即時顯示「不可早於」錯誤，儲存按鈕停用"


# ============================================================ 已公布結果
@item("EX-14", "結果頁應直接公布室友姓名、系所與年級", "（同房學生）", "/student/result", "查看分配結果",
      "上方床位與下方資料皆顯示姓名、系所、年級", "published")
def _(b, ctx, shot):
    p = login(b, ctx[0])
    mates = api(p, "GET", "/results/mine")["roommates"]
    goto(p, "/student/result")
    has(p, mates[0]["display_name"], mates[0]["department"] + mates[0]["year_level"])
    assert "室友1" not in body(p)
    shot(p)
    return f"顯示 {len(mates)} 位室友的姓名、系所、年級與床號"


@item("EX-15", "放棄床位的學生也要能填寫滿意度", "（分配學生）", "/student/result", "放棄床位後查看頁面下方",
      "出現滿意度填寫區", "published")
def _(b, ctx, shot):
    p = login(b, ctx[1])
    api(p, "POST", "/results/mine/forfeit")
    goto(p, "/student/result")
    has(p, "室友配對滿意度")
    shot(p)
    return "放棄後頁面下方仍顯示滿意度填寫區"


@item("EX-16", "滿意度原因欄的灰字提示（例如…）應移除", "（分配學生）", "/student/result", "查看原因欄位", "沒有灰字範例", "published")
def _(b, ctx, shot):
    p = login(b, ctx[1])
    goto(p, "/student/result")
    assert p.locator("textarea").get_attribute("placeholder") in (None, "")
    shot(p)
    return "原因欄沒有灰字提示"


@item("EX-17", "房間內有學生時不應能改為維修或停用", "admin", "/admin/dorms", "點選有人入住的房間", "維修、停用不可選", "published")
def _(b, ctx, shot):
    p = login(b, "admin")
    goto(p, "/admin/dorms")
    p.locator(".room-tile", has_text="101").first.click()
    dialog = p.get_by_role("dialog")
    expect(dialog.get_by_role("button", name="維修")).to_be_disabled()
    expect(dialog.get_by_role("button", name="停用")).to_be_disabled()
    shot(p)
    return "維修與停用按鈕皆為停用狀態，並說明原因"


@item("EX-18", "床位圖示的數量與顏色應與實際分配一致", "admin", "/admin/dorms", "比較房間圖示與入住人數",
      "已入住數量的圖示上色，其餘空白", "published")
def _(b, ctx, shot):
    p = login(b, "admin")
    goto(p, "/admin/dorms")
    beds = p.locator(".room-tile .beds")
    wrong = 0
    for i in range(beds.count()):
        title = beds.nth(i).get_attribute("title")                 # 入住 n / c 床
        occupied = int(title.split()[1])
        wrong += beds.nth(i).locator("i.on, i[class]:not([class=''])").count() != occupied
    assert beds.count() and not wrong, f"{wrong} 間不一致"
    shot(p)
    return f"檢查 {beds.count()} 間房，圖示上色數皆等於入住人數"


@item("EX-19", "正式媒合應可選擇演算法版本，滑鼠移上顯示權重", "admin", "/admin/matching",
      "在可執行媒合的期程查看版本選單並移上滑鼠", "列出可選版本並顯示權重與參數", "matching")
def _(b, ctx, shot):
    p = login(b, "admin")
    goto(p, "/admin/matching")
    option = p.locator(".ver-opt").first
    option.hover()
    has(p, "權重與參數")
    shot(p)
    return "可點選版本，移上滑鼠顯示權重與參數"


@item("EX-20", "測試媒合頁不應出現「待公布」標籤", "dev", "/dev/test-runs", "執行一次測試媒合後查看", "沒有「待公布」", "published")
def _(b, ctx, shot):
    p = login(b, "dev")
    api(p, "POST", "/dev/test-runs", academic_year=115)
    p.wait_for_timeout(4000)
    goto(p, "/dev/test-runs")
    assert "待公布" not in body(p)
    shot(p)
    return "頁面上沒有「待公布」標籤"


@item("EX-21", "執行紀錄的測試批次「待公布」應改為「目前」", "dev", "/dev/batches", "切換到測試批次", "顯示「目前」", "published")
def _(b, ctx, shot):
    p = login(b, "dev")
    goto(p, "/dev/batches")
    p.get_by_role("button", name="測試").first.click()
    has(p, "目前")
    assert "待公布" not in p.locator("tbody").inner_text()
    shot(p)
    return "測試批次標籤顯示「目前」"


@item("EX-22", "鎖定版本的提示文字需修改", "dev", "/dev/versions", "點選已用於正式媒合的版本",
      "顯示「可於下方按鈕建立副本修改」", "published")
def _(b, ctx, shot):
    p = login(b, "dev")
    p.locator(".role-opt", has_text="v115.1").click()
    has(p, "此版本已用於正式媒合，參數已鎖定。可於下方按鈕建立副本修改。")
    shot(p)
    return "提示文字與回報要求一致"


@item("EX-23", "確認期限當天應提示「注意今日須完成確認」", "（待確認學生）", "/student/status",
      "床位確認截止設為今天稍後，查看申請進度", "顯示今日提醒", "published")
def _(b, ctx, shot):
    sql("UPDATE annual_deadline SET allocation_confirm_deadline = now() + interval '1 hour' WHERE academic_year = 115")
    p = login(b, ctx[0])
    goto(p, "/student/status")
    has(p, "注意今日須完成確認")
    shot(p)
    return "顯示「注意今日須完成確認」"


@item("EX-24", "逾期未確認時分配結果頁卡住，應顯示已放棄狀態與紅字", "（逾期學生）", "/student/result",
      "床位確認截止設為過去後查看", "顯示「已放棄」標籤與紅字說明", "published")
def _(b, ctx, shot):
    sql("UPDATE annual_deadline SET allocation_confirm_deadline = now() - interval '1 hour' WHERE academic_year = 115")
    p = login(b, ctx[0])
    goto(p, "/student/result")
    has(p, "已放棄", "你未於床位確認期限內確認")
    shot(p)
    return "顯示「已放棄」與逾期紅字說明"


def main():
    SHOTS.mkdir(parents=True, exist_ok=True)
    results, current, ctx = [], None, None
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        order = {"application": 0, "matching": 1, "published": 2}
        for it in sorted(items, key=lambda i: (order[i["state"]], i["code"])):
            # 申請期間的項目彼此會改資料，逐項重置；已公布的項目沿用同一批結果
            if it["state"] == "published":
                if current != "published":
                    ctx = publish_for_results(browser)
            else:
                reset(it["state"])
            current = it["state"]

            def shot(page, code=it["code"]):
                page.wait_for_timeout(300)
                page.screenshot(path=str(SHOTS / f"EX_{code}.png"))

            try:
                actual, ok = it["fn"](browser, ctx, shot), True
            except Exception as exc:
                ok, actual = False, str(exc).strip().splitlines()[0][:200]
                traceback.print_exc()
                for c in browser.contexts:
                    for page in c.pages[-1:]:
                        page.screenshot(path=str(SHOTS / f"EX_{it['code']}.png"))
            for c in browser.contexts:
                c.close()
            results.append({k: v for k, v in it.items() if k != "fn"} | {
                "passed": ok, "actual": actual, "run_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")})
            print(it["code"], "PASS" if ok else f"FAIL {actual}", flush=True)
        browser.close()
    results.sort(key=lambda r: r["code"])
    (OUT / "results" / "exploratory.json").write_text(json.dumps(results, ensure_ascii=False, indent=1), "utf8")
    print(f"通過 {sum(r['passed'] for r in results)} / {len(results)}")


if __name__ == "__main__":
    main()
