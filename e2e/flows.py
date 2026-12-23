"""整合測試（IT-SW-01～06，依文件 B 泳道圖）與端到端情境 A／B：瀏覽器自動操作並錄影。

用法（專案根目錄）：python e2e/flows.py [IT-SW-01 ... E2E-A E2E-B]
影片存 docs/F測試紀錄/videos/，結果存 results/flows.json。
"""
import json
import shutil
import sys
import time
import traceback
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from playwright.sync_api import expect, sync_playwright

from common import BASE, OUT, PASSWORDS, button, fill_application, goto, reset

VIDEOS, SHOTS = OUT / "videos", OUT / "screenshots"
RESULT = OUT / "results" / "flows.json"


def sign_in(p, account, password=None):
    """同一個分頁切換帳號，讓一支影片看得到整個跨角色流程。"""
    p.goto(f"{BASE}/login")
    p.evaluate("localStorage.clear()")
    p.goto(f"{BASE}/login")
    p.fill("#account", account)
    p.fill("#password", password or PASSWORDS.get(account, "student123"))
    button(p, "登入").click()
    if password is None:
        p.wait_for_url(lambda url: "/login" not in url)
    p.wait_for_load_state("networkidle")


def see(p, value, timeout=15000):
    expect(p.get_by_text(value).first).to_be_visible(timeout=timeout)
    p.wait_for_timeout(700)          # 讓影片看得清楚


def team_up(p, leader, member):
    sign_in(p, leader)
    goto(p, "/student/team")
    p.get_by_placeholder("輸入同學學號").fill(member)
    button(p, "加入").click()
    see(p, member)
    p.get_by_role("button", name="送出邀請").click()
    see(p, "待成員確認")
    sign_in(p, member)
    goto(p, "/student/team")
    p.get_by_role("button", name="收到的邀請").click()
    button(p, "同意加入").click()
    p.get_by_role("dialog").get_by_role("button", name="同意", exact=True).click()
    see(p, "已成立")


def apply(p, student):
    sign_in(p, student)
    fill_application(p)
    button(p, "確認送出").click()
    see(p, "申請已送出！")


def approve(p, student):
    sign_in(p, "admin")
    p.get_by_placeholder("搜尋姓名或學號").fill(student)
    p.locator("tbody").get_by_role("button", name="審核").click()
    p.get_by_role("dialog").get_by_role("button", name="核准").click()
    see(p, "已核准 1 筆申請")


def close_application_period(p):
    sign_in(p, "admin")
    goto(p, "/admin/schedule")
    now = datetime.now(ZoneInfo("Asia/Taipei"))
    inputs = p.locator("input[type=datetime-local]")
    # 畫面順序：申請開放、發起組隊截止、回覆組隊截止、申請截止、床位確認截止
    for i, days in enumerate((-30, -20, -15, -1, 14)):
        inputs.nth(i).fill((now + timedelta(days=days)).strftime("%Y-%m-%dT%H:%M"))
    button(p, "儲存期程").click()
    see(p, "期程已儲存")


def match_and_publish(p):
    sign_in(p, "admin")
    goto(p, "/admin/matching")
    button(p, "開始正式媒合").click()
    expect(p.get_by_role("button", name="公布結果")).to_be_visible(timeout=120000)
    p.wait_for_timeout(1500)
    button(p, "公布結果").click()
    button(p, "確認公布").click()
    see(p, "結果已於")


def confirm_and_rate(p, student):
    sign_in(p, student)
    goto(p, "/student/result")
    see(p, "號床")
    button(p, "確認入住").click()
    p.get_by_role("dialog").get_by_role("button", name="確認入住").click()
    see(p, "已確認")
    p.locator(".big-opt", has_text="滿意").first.click()
    p.get_by_role("button", name="送出", exact=True).click()
    see(p, "感謝你的回饋")


# ---------------------------------------------------------------- 整合測試（沿用同一份資料依序執行）
def it01(p):
    sign_in(p, "115000001")
    see(p, "開始申請宿舍")
    sign_in(p, "G15000001", "student123")
    see(p, "非在學")


def it02(p):
    team_up(p, "115000001", "115000003")
    apply(p, "115000001")
    sign_in(p, "115000003")
    see(p, "此申請由隊長")


def it03(p):
    approve(p, "115000001")
    sign_in(p, "115000003")
    goto(p, "/student/notifications")
    see(p, "住宿申請已核准")


def it04(p):
    close_application_period(p)
    match_and_publish(p)
    sign_in(p, "115000001")
    goto(p, "/student/result")
    see(p, "你的室友")
    see(p, "隊友")


def it05(p):
    confirm_and_rate(p, "115000001")
    sign_in(p, "admin")
    goto(p, "/admin/allocations")
    p.get_by_placeholder("搜尋姓名、學號或房號").fill("115000001")
    see(p, "已確認")
    sign_in(p, "dev")
    goto(p, "/dev/stats")
    see(p, "滿意")


def it06(p):
    sign_in(p, "dev")
    goto(p, "/dev/test-runs")
    button(p, "產生").click()
    p.get_by_placeholder("例如 均勻分布 80%").fill("整合測試資料")
    button(p, "產生資料集").click()
    p.locator(".role-opt", has_text="整合測試資料").click()
    button(p, "開始測試媒合").click()
    expect(p.get_by_role("heading", name="測試結果")).to_be_visible(timeout=120000)
    p.wait_for_timeout(1500)
    goto(p, "/dev/batches")
    button(p, "詳細").first.click()
    see(p, "參數快照")
    sign_in(p, "admin")
    goto(p, "/admin/allocations")
    p.get_by_placeholder("搜尋姓名、學號或房號").fill("115000001")
    see(p, "已確認")                     # 測試媒合不影響正式分配結果


# ---------------------------------------------------------------- E2E
def e2e_a(p, step):
    with step("A-1"):
        sign_in(p, "admin")
        see(p, "申請查詢與審核")
    with step("A-2"):
        goto(p, "/admin/dorms")
        button(p, "新增房間").click()
        p.get_by_role("dialog").locator("input").first.fill("601")
        p.get_by_role("dialog").get_by_role("button", name="新增", exact=True).click()
        see(p, "自動建立 4 張床")
    with step("A-3"):
        button(p, "6F").click()
        p.locator(".room-tile", has_text="601").click()
        p.get_by_role("dialog").get_by_role("button", name="維修").click()
        see(p, "601 已設為「維修」")
    with step("A-4"):
        button(p, "1F").click()
        p.get_by_label("房型").select_option("2")
        expect(p.locator(".room-tile")).to_have_count(2)
        p.wait_for_timeout(700)
    with step("A-5"):
        button(p, "宿舍資料").click()
        p.get_by_role("dialog").locator(".field", has_text="說明").locator("input").fill("E2E 修改")
        button(p, "儲存").click()
        see(p, "宿舍資料已更新")
    with step("A-6"):
        goto(p, "/admin/schedule")
        field = p.locator("input[type=datetime-local]").nth(4)
        later = datetime.strptime(field.input_value(), "%Y-%m-%dT%H:%M") + timedelta(days=7)
        field.fill(later.strftime("%Y-%m-%dT%H:%M"))
        button(p, "儲存期程").click()
        see(p, "期程已儲存")
    with step("A-7"):
        goto(p, "/admin/logs")
        button(p, "期程設定").last.click()
        expect(p.locator("tbody tr").first).to_contain_text("期程設定")
        p.wait_for_timeout(700)


def e2e_b(p, step):
    with step("1"):
        team_up(p, "115000001", "115000003")
    with step("2"):
        apply(p, "115000001")
    with step("3"):
        approve(p, "115000001")
    with step("4"):
        close_application_period(p)
    with step("5"):
        match_and_publish(p)
    with step("6"):
        confirm_and_rate(p, "115000001")
    with step("7"):
        sign_in(p, "dev")
        goto(p, "/dev/stats")
        see(p, "不滿意")


FLOWS = {"IT-SW-01": it01, "IT-SW-02": it02, "IT-SW-03": it03, "IT-SW-04": it04, "IT-SW-05": it05,
         "IT-SW-06": it06, "E2E-A": e2e_a, "E2E-B": e2e_b}


def main(selected):
    VIDEOS.mkdir(parents=True, exist_ok=True)
    results = json.loads(RESULT.read_text("utf8")) if RESULT.exists() else {}
    tmp = OUT / "videos" / "_tmp"
    with sync_playwright() as pw:
        browser = pw.chromium.launch(slow_mo=150)
        for name, fn in FLOWS.items():
            if selected and name not in selected:
                continue
            # IT-SW 依泳道圖順序共用資料：只在第一段重置；E2E 各自重置
            if name in ("IT-SW-01", "E2E-A", "E2E-B"):
                reset("application")
            ctx = browser.new_context(viewport={"width": 1280, "height": 800}, locale="zh-TW",
                                      timezone_id="Asia/Taipei", record_video_dir=str(tmp),
                                      record_video_size={"width": 1280, "height": 800})
            page = ctx.new_page()
            steps = []

            class step:
                def __init__(self, sid):
                    self.sid = sid

                def __enter__(self):
                    self.t = time.time()

                def __exit__(self, exc_type, exc, tb):
                    page.screenshot(path=str(SHOTS / f"{name}_{self.sid}.png"))
                    steps.append({"step": self.sid, "passed": exc is None, "seconds": round(time.time() - self.t, 1)})

            start = time.time()
            try:
                fn(page, step) if name.startswith("E2E") else fn(page)
                ok, reason = True, ""
            except Exception as exc:
                ok, reason = False, str(exc).strip().splitlines()[0]
                traceback.print_exc()
            page.screenshot(path=str(SHOTS / f"{name}.png"))
            video = page.video.path()
            ctx.close()
            shutil.move(video, VIDEOS / f"{name}.webm")
            results[name] = {"passed": ok, "reason": reason, "seconds": round(time.time() - start, 1),
                             "steps": steps, "run_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
            RESULT.write_text(json.dumps(results, ensure_ascii=False, indent=1), "utf8")
            print(name, "PASS" if ok else f"FAIL {reason}", results[name]["seconds"], "s", flush=True)
        browser.close()
    shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main(sys.argv[1:])
