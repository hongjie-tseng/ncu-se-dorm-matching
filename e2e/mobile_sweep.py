"""手機寬度掃描：三種角色的所有頁面在 320／360／390 寬度是否水平超出（興趣標籤以全選的長內容測試）。

用法（專案根目錄，需先啟動 -p dormtest 測試環境）：python e2e/mobile_sweep.py
超出時列出元素並截圖到 docs/F測試紀錄/screenshots/sweep_*.png，結束代碼為 1。
"""
import sys
from playwright.sync_api import sync_playwright
from common import BASE, ROOT, COMPOSE, OUT, reset, goto, PASSWORDS
from ui_cases import publish_for_results
import subprocess

SQL = """insert into dorm_interest(application_id, interest_id)
 select a.application_id, i.interest_id from dorm_application a cross join interest i on conflict do nothing;"""

def sql(s):
    r = subprocess.run([*COMPOSE, "exec", "-T", "db", "psql", "-U", "dorm", "-d", "dorm", "-v", "ON_ERROR_STOP=1", "-c", s], cwd=ROOT, capture_output=True, text=True, encoding="utf8", errors="replace")
    print(r.stdout.strip() or r.stderr.strip())

FOUND = []

def scan(pw, b, account, paths, tag):
    for width in (320, 360, 390):
        dev = {k: v for k, v in pw.devices["iPhone 13"].items() if k != "default_browser_type"}
        dev["viewport"] = {"width": width, "height": 844}; dev["screen"] = {"width": width, "height": 844}
        ctx = b.new_context(**dev, locale="zh-TW", timezone_id="Asia/Taipei"); p = ctx.new_page()
        p.goto(f"{BASE}/login"); p.fill("#account", account); p.fill("#password", PASSWORDS.get(account, "student123"))
        p.get_by_role("button", name="登入").click(); p.wait_for_url(lambda u: "/login" not in u); p.wait_for_load_state("networkidle")
        for path in paths:
            goto(p, path); p.wait_for_timeout(400)
            extra = p.evaluate("document.documentElement.scrollWidth") - width
            if extra > 0:
                who = p.evaluate("""w=>{const bad=[...document.querySelectorAll('body *')].filter(e=>{const r=e.getBoundingClientRect();if(r.right<=w+0.5||!r.width)return false;
                  for(let a=e.parentElement;a;a=a.parentElement){const o=getComputedStyle(a).overflowX;if(o!=='visible'&&a!==document.body&&a!==document.documentElement)return false}return true});
                  return bad.slice(-4).map(e=>e.tagName+'.'+e.className+' '+Math.round(e.getBoundingClientRect().right))}""", width)
                FOUND.append(path)
                print(tag, account, width, path, "超出", extra, who)
                p.screenshot(path=f"{OUT}/screenshots/sweep_{tag}_{width}{path.replace('/','_')}.png", full_page=True)
            else:
                print(tag, account, width, path, "OK")
        ctx.close()

with sync_playwright() as pw:
    b = pw.chromium.launch()
    st = ["/student/status", "/student/apply", "/student/team", "/student/result", "/student/notifications"]
    publish_for_results(b); sql(SQL)
    scan(pw, b, "115000001", st, "pub")
    scan(pw, b, "admin", ["/admin/applications", "/admin/matching", "/admin/allocations", "/admin/dorms", "/admin/schedule", "/admin/logs", "/admin/stats"], "adm")
    scan(pw, b, "dev", ["/dev/versions", "/dev/test-runs", "/dev/batches", "/dev/stats"], "dev")
    reset("application")
    scan(pw, b, "115000001", st, "app")
print(f"超出寬度的頁面組合：{len(FOUND)}")
sys.exit(1 if FOUND else 0)
