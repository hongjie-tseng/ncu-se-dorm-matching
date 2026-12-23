"""E2E 共用：重置測試環境（dormtest）、登入。網址預設 http://localhost:8090。"""
import os
import subprocess
from pathlib import Path

from playwright.sync_api import Browser, Page, expect

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent / "docs" / "F測試紀錄"
for _d in ("screenshots", "results", "videos"):          # 乾淨環境第一次執行時先建立輸出資料夾
    (OUT / _d).mkdir(parents=True, exist_ok=True)
BASE = os.environ.get("E2E_BASE_URL", "http://localhost:8090")
COMPOSE = ["docker", "compose", "-p", "dormtest", "-f", "docker-compose.yml", "-f", "e2e/docker-compose.test.yml"]
PASSWORDS = {"admin": "admin123", "dev": "dev123"}
expect.set_options(timeout=15000)


def reset(scenario: str = "application", students: int = 300) -> None:
    for args in (["scripts.init_db", "--reset"],
                 ["scripts.seed_demo", "--scenario", scenario, "--students", str(students)]):
        subprocess.run([*COMPOSE, "exec", "-T", "api", "python", "-m", *args], cwd=ROOT, check=True,
                       capture_output=True)


def login(browser: Browser, account: str, password: str | None = None, **context) -> Page:
    ctx = browser.new_context(viewport={"width": 1280, "height": 800}, locale="zh-TW",
                              timezone_id="Asia/Taipei", **context)
    page = ctx.new_page()
    page.goto(f"{BASE}/login")
    page.fill("#account", account)
    page.fill("#password", password or PASSWORDS.get(account, "student123"))
    page.get_by_role("button", name="登入").click()
    if password is None:
        page.wait_for_url(lambda url: "/login" not in url)
        page.wait_for_load_state("networkidle")
    return page


def goto(page: Page, path: str) -> None:
    page.goto(f"{BASE}{path}")
    page.wait_for_load_state("networkidle")


def button(page: Page, name: str):
    return page.get_by_role("button", name=name)


LIFESTYLE_PICKS = ["22點~00點", "短時間", "25–26°C", "否", "每週", "是", "06點~09點"]


def fill_application(page: Page, priority: str = "生活習慣為主") -> None:
    """走完住宿申請五步驟，停在「確認送出」頁。"""
    goto(page, "/student/apply")
    page.locator("input[type=checkbox]").check()
    button(page, "下一步").click()
    cards = page.locator(".dorm-card")
    for i in range(3):
        cards.nth(i).click()
    button(page, "下一步").click()
    blocks = page.locator(".q-block")
    for i, choice in enumerate(LIFESTYLE_PICKS):
        blocks.nth(i).get_by_role("button", name=choice, exact=True).click()
    button(page, "下一步").click()
    for name in ("聽音樂", "閱讀"):
        page.locator(".chip", has_text=name).first.click()
    page.locator(".big-opt", has_text=priority).click()
    button(page, "下一步").click()
