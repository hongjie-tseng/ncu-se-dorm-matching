"""端到端情境 C：手機尺寸（390×844、觸控）下學生端完整操作，並檢查版面沒有水平捲動。

用法（專案根目錄）：python e2e/mobile.py
"""
import json
import shutil
import time
import traceback
from datetime import datetime

from playwright.sync_api import expect, sync_playwright

from common import BASE, OUT, button, fill_application, goto, reset
from flows import approve, close_application_period, match_and_publish, see, sign_in
from ui_cases import publish_for_results  # noqa: F401  (共用相同的重置設定)

SHOTS, VIDEOS = OUT / "screenshots", OUT / "videos"


def overflow(page):
    """回傳版面超出手機螢幕寬度的像素數（0 = 沒有水平超出）。

    手機瀏覽器遇到過寬內容會把版面撐寬，所以要和實際螢幕寬度 390 比較，不能和 innerWidth 比。
    """
    return page.evaluate("Math.max(document.documentElement.scrollWidth, window.innerWidth) - screen.width")


def main():
    reset("application")
    steps = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(slow_mo=150)
        device = {k: v for k, v in pw.devices["iPhone 13"].items() if k != "default_browser_type"}
        device["viewport"] = {"width": 390, "height": 844}
        tmp = VIDEOS / "_tmp_m"
        phone = browser.new_context(**device, locale="zh-TW", timezone_id="Asia/Taipei",
                                    record_video_dir=str(tmp), record_video_size={"width": 390, "height": 844})
        desk = browser.new_context(viewport={"width": 1280, "height": 800}, locale="zh-TW", timezone_id="Asia/Taipei")
        p, admin = phone.new_page(), desk.new_page()

        def step(sid, title, action):
            start = time.time()
            try:
                action()
                p.wait_for_load_state("networkidle")
                p.wait_for_timeout(600)
                extra = overflow(p)
                ok, reason = extra <= 0, "" if extra <= 0 else f"版面超出畫面 {extra}px"
            except Exception as exc:
                traceback.print_exc()
                ok, reason = False, str(exc).strip().splitlines()[0]
            p.screenshot(path=str(SHOTS / f"E2E-C_{sid}.png"))
            steps.append({"step": sid, "title": title, "passed": ok, "reason": reason,
                          "seconds": round(time.time() - start, 1)})
            print(sid, title, "PASS" if ok else f"FAIL {reason}", flush=True)

        def login_phone():
            sign_in(p, "115000001")
            see(p, "開始申請宿舍")

        def team():
            goto(p, "/student/team")
            p.get_by_placeholder("輸入同學學號").fill("115000003")
            button(p, "加入").click()
            see(p, "115000003")
            p.get_by_role("button", name="送出邀請").click()
            see(p, "待成員確認")

        def accept():
            sign_in(p, "115000003")
            goto(p, "/student/team")
            p.get_by_role("button", name="收到的邀請").click()
            button(p, "同意加入").click()
            p.get_by_role("dialog").get_by_role("button", name="同意", exact=True).click()
            see(p, "已成立")

        def apply():
            sign_in(p, "115000001")
            fill_application(p)
            button(p, "確認送出").click()
            see(p, "申請已送出！")

        def progress():
            goto(p, "/student/status")
            see(p, "申請審核中")

        def result():
            approve(admin, "115000001")
            close_application_period(admin)
            match_and_publish(admin)
            sign_in(p, "115000001")
            goto(p, "/student/result")
            see(p, "號床")

        def confirm():
            button(p, "確認入住").click()
            p.get_by_role("dialog").get_by_role("button", name="確認入住").click()
            see(p, "已確認")

        def rate():
            p.locator(".big-opt", has_text="滿意").first.click()
            p.evaluate("window.scrollTo(0, document.body.scrollHeight)")     # 使用者往下捲到送出鈕
            p.get_by_role("button", name="送出", exact=True).click()
            see(p, "感謝你的回饋")

        def notes():
            goto(p, "/student/notifications")
            expect(p.locator(".noti").first).to_be_visible()

        for sid, title, action in (("C-1", "登入", login_phone), ("C-2", "發起組隊", team), ("C-3", "同意邀請", accept),
                                   ("C-4", "填寫並送出住宿申請", apply), ("C-5", "查看申請進度", progress),
                                   ("C-6", "查看分配結果與室友", result), ("C-7", "確認入住", confirm),
                                   ("C-8", "填寫滿意度", rate), ("C-9", "查看通知", notes)):
            step(sid, title, action)
        video = p.video.path()
        phone.close()
        desk.close()
        shutil.move(video, VIDEOS / "E2E-C.webm")
        browser.close()
    shutil.rmtree(tmp, ignore_errors=True)
    (OUT / "results" / "mobile.json").write_text(json.dumps(
        {"steps": steps, "run_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}, ensure_ascii=False, indent=1), "utf8")
    print(f"通過 {sum(s['passed'] for s in steps)} / {len(steps)}")


if __name__ == "__main__":
    main()
