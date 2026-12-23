"""功能單元測試（TC_1.0～TC_8.0）：以 Playwright 操作瀏覽器逐案驗證、擷取畫面，結果寫入 results/ui_cases.json。

用法（專案根目錄）：python e2e/ui_cases.py [模組編號 ...]
指定模組時只重跑該模組，其他模組沿用上次結果。
"""
import json
import sys
import traceback
from datetime import datetime

from playwright.sync_api import expect, sync_playwright

from common import OUT, button, fill_application, goto, login, reset

SHOTS = OUT / "screenshots"
RESULT = OUT / "results" / "ui_cases.json"
MODULES: list[dict] = []


def module(code, name, goal, scenario):
    MODULES.append({"code": code, "name": name, "goal": goal, "scenario": scenario, "cases": []})


def case(name, desc, *steps):
    """steps: (測試程序, 輸入資料, 預期結果)"""
    def wrap(fn):
        m = MODULES[-1]
        m["cases"].append({"id": f"{m['code']}-{len(m['cases']) + 1}", "name": name, "desc": desc,
                           "steps": steps, "fn": fn})
        return fn
    return wrap


def text(page, value):
    expect(page.get_by_text(value).first).to_be_visible()


# ================================================================ 1.0
module("TC_1.0", "使用者與身分管理", "測試登入、學籍資格確認與角色權限控管是否正常。", "application")


@case("登入：在學學生成功登入", "測試以學號與正確密碼登入並進入學生首頁。",
      ("開啟登入頁", "", "顯示帳號與密碼欄位"), ("輸入帳號密碼後點選登入", "115000001／正確密碼", "登入成功並進入「申請進度」"))
def _(b, shot):
    p = login(b, "115000001")
    expect(p).to_have_url(__import__("re").compile("/student/status"))
    text(p, "開始申請宿舍")
    shot(p)


@case("登入：密碼錯誤", "測試密碼錯誤時的錯誤提示。",
      ("輸入正確帳號與錯誤密碼後登入", "115000001／wrong", "顯示帳號或密碼錯誤並停留登入頁"))
def _(b, shot):
    p = login(b, "115000001", "wrong")
    expect(p.locator(".callout.err")).to_be_visible()
    assert "/login" in p.url
    shot(p)


@case("登入：非在學學生拒絕", "測試已畢業與休學學號不得使用系統。",
      ("以已畢業學號登入", "G15000001", "拒絕登入並說明學籍狀態"), ("以休學學號登入", "X15000002", "拒絕登入並說明學籍狀態"))
def _(b, shot):
    p = login(b, "G15000001", "student123")
    text(p, "非在學")
    shot(p)
    p2 = login(b, "X15000002", "student123")
    text(p2, "非在學")


@case("權限：不可開啟其他角色頁面", "測試學生直接輸入後台網址時的存取控制。",
      ("以學生登入", "115000001", "進入學生端"), ("於網址列開啟管理員頁面", "/admin/applications", "顯示需要「宿舍管理員」身分"))
def _(b, shot):
    p = login(b, "115000001")
    goto(p, "/admin/applications")
    text(p, "此頁面需要「宿舍管理員」身分")
    shot(p)


# ================================================================ 2.0
module("TC_2.0", "住宿申請", "測試住宿申請與偏好問卷的步驟式填寫、防呆與重複申請檢查是否正常。", "application")


@case("住宿申請：成功送出", "測試學生依五個步驟完成住宿申請。",
      ("進入住宿申請並勾選告知事項", "同意", "可進入下一步"), ("依序點選三個宿舍志願", "三棟宿舍", "顯示第 1～3 志願"),
      ("填寫生活習慣、興趣與媒合偏好", "7 題＋2 項興趣", "可進入確認頁"), ("點選確認送出", "", "顯示「申請已送出」"))
def _(b, shot):
    p = login(b, "115000001")
    fill_application(p)
    shot(p, "確認頁")
    button(p, "確認送出").click()
    text(p, "申請已送出！")
    shot(p)


@case("住宿申請：資料未完成不可前進", "測試必填資料未完成時按鈕停用。",
      ("未勾選告知事項", "", "「下一步」停用"), ("只選兩個宿舍志願", "兩棟", "「下一步」停用"))
def _(b, shot):
    p = login(b, "115000002")
    goto(p, "/student/apply")
    expect(button(p, "下一步")).to_be_disabled()
    p.locator("input[type=checkbox]").check()
    button(p, "下一步").click()
    p.locator(".dorm-card").nth(0).click()
    p.locator(".dorm-card").nth(1).click()
    expect(button(p, "下一步")).to_be_disabled()
    shot(p)


@case("住宿申請：重複申請提示", "測試已有有效申請時不可再次申請。",
      ("已送出申請的學生再次進入住宿申請", "115000001", "顯示本學年度已有有效申請"))
def _(b, shot):
    p = login(b, "115000001")
    goto(p, "/student/apply")
    text(p, "您本學年度已有有效申請")
    shot(p)


@case("申請進度：查看自己送出的內容", "測試申請狀態與內容查詢。",
      ("進入申請進度", "115000001", "顯示「待審核」、志願與問卷內容"))
def _(b, shot):
    p = login(b, "115000001")
    text(p, "申請審核中")
    text(p, "待審核")
    shot(p)


# ================================================================ 3.0
module("TC_3.0", "組隊管理", "測試發起組隊、成員資格檢查與邀請回覆的狀態轉換是否正常。", "application")


def invite(p, *ids):
    goto(p, "/student/team")
    for sid in ids:
        p.get_by_placeholder("輸入同學學號").fill(sid)
        button(p, "加入").click()
        text(p, sid)


@case("組隊：發起邀請成功", "測試隊長輸入成員學號發起組隊。",
      ("進入組隊頁並輸入成員學號", "115000003、115000005", "顯示成員姓名、系所、年級"),
      ("點選送出邀請", "", "隊伍狀態為「待成員確認」"))
def _(b, shot):
    p = login(b, "115000001")
    invite(p, "115000003", "115000005")
    p.get_by_role("button", name="送出邀請").click()
    text(p, "待成員確認")
    shot(p)


@case("組隊：性別不同不可邀請", "測試成員性別須與隊長相同。",
      ("輸入不同性別的學號後點選加入", "隊長 115000007、成員 115000008", "顯示「性別與隊長不同」"))
def _(b, shot):
    p = login(b, "115000007")
    goto(p, "/student/team")
    p.get_by_placeholder("輸入同學學號").fill("115000008")
    button(p, "加入").click()
    text(p, "性別與隊長不同")
    shot(p)


def reply(p, button_name, confirm_name):
    goto(p, "/student/team")
    p.get_by_role("button", name="收到的邀請").click()
    button(p, button_name).click()
    p.get_by_role("dialog").get_by_role("button", name=confirm_name, exact=True).click()


@case("組隊：全員同意後成立", "測試受邀成員全部同意後隊伍成立。",
      ("成員 115000003 同意邀請", "同意", "回覆進度更新"), ("成員 115000005 同意邀請", "同意", "隊伍狀態改為「已成立」"))
def _(b, shot):
    reply(login(b, "115000003"), "同意加入", "同意")
    p = login(b, "115000005")
    reply(p, "同意加入", "同意")
    text(p, "已成立")
    shot(p)


@case("組隊：任一成員拒絕則取消", "測試成員拒絕時整隊作廢。",
      ("隊長發起組隊", "115000002 邀請 115000004", "待成員確認"), ("受邀成員婉拒", "婉拒", "隊伍取消，隊長看到已取消提示"))
def _(b, shot):
    leader = login(b, "115000002")
    invite(leader, "115000004")
    leader.get_by_role("button", name="送出邀請").click()
    text(leader, "待成員確認")
    reply(login(b, "115000004"), "婉拒", "婉拒")
    goto(leader, "/student/team")
    text(leader, "已取消，可以重新組隊或改為個人申請")
    shot(leader)


# ================================================================ 4.0
module("TC_4.0", "媒合結果確認", "測試分配結果查詢、床位確認與放棄、滿意度回饋是否正常。", "published")


@case("分配結果：查看床位與室友", "測試公布後學生查看分配結果。",
      ("學生進入分配結果", "已分配學生", "顯示宿舍、房號、床位、確認期限與室友資訊"))
def _(b, shot, ids):
    p = login(b, ids[0])
    goto(p, "/student/result")
    text(p, "號床")
    text(p, "你的室友")
    shot(p)


@case("床位：確認入住", "測試在期限內確認床位。",
      ("點選確認入住", "", "跳出確認視窗"), ("再次確認", "", "狀態改為「已確認」"))
def _(b, shot, ids):
    p = login(b, ids[0])
    goto(p, "/student/result")
    button(p, "確認入住").click()
    p.get_by_role("dialog").get_by_role("button", name="確認入住").click()
    text(p, "已確認")
    shot(p)


@case("床位：放棄需輸入確認文字", "測試放棄床位的防呆。",
      ("點選放棄床位", "", "「確定放棄」停用"), ("輸入確認文字後送出", "放棄", "狀態改為「已放棄」"))
def _(b, shot, ids):
    p = login(b, ids[1])
    goto(p, "/student/result")
    button(p, "放棄床位").click()
    expect(button(p, "確定放棄")).to_be_disabled()
    p.get_by_placeholder("放棄").fill("放棄")
    button(p, "確定放棄").click()
    text(p, "你已放棄此床位")
    shot(p)


@case("滿意度：不滿意須填原因", "測試滿意度回饋的必填規則。",
      ("選擇不滿意且未填原因", "不滿意", "「送出」停用"), ("填寫原因後送出", "作息差異較大", "顯示感謝回饋"))
def _(b, shot, ids):
    p = login(b, ids[0])
    goto(p, "/student/result")
    p.locator(".big-opt", has_text="不滿意").click()
    send = p.get_by_role("button", name="送出", exact=True)
    expect(send).to_be_disabled()
    p.locator("textarea").fill("作息差異較大")
    send.click()
    text(p, "感謝你的回饋")
    shot(p)


# ================================================================ 5.0
module("TC_5.0", "系統通知", "測試事件通知的產生、查看與已讀標示是否正常。", "application")


@case("通知：收到組隊邀請", "測試組隊邀請產生站內通知。",
      ("隊長發起組隊", "115000001 邀請 115000003", "送出成功"), ("受邀成員開啟通知", "115000003", "出現「邀請您組隊」且為未讀"))
def _(b, shot):
    leader = login(b, "115000001")
    invite(leader, "115000003")
    leader.get_by_role("button", name="送出邀請").click()
    text(leader, "待成員確認")
    p = login(b, "115000003")
    goto(p, "/student/notifications")
    text(p, "邀請您組隊")
    expect(p.locator(".noti.unread")).to_have_count(1)
    shot(p)


@case("通知：全部標為已讀", "測試批次已讀。",
      ("點選全部已讀", "115000003", "未讀數歸零"))
def _(b, shot):
    p = login(b, "115000003")
    goto(p, "/student/notifications")
    button(p, "全部已讀").click()
    text(p, "全部通知都已讀取")
    shot(p)


@case("通知：點選連結前往功能頁", "測試通知連結導向。",
      ("點選通知中的「前往查看」", "", "導向組隊頁面"))
def _(b, shot):
    p = login(b, "115000003")
    goto(p, "/student/notifications")
    button(p, "前往查看").first.click()
    p.wait_for_url("**/student/team")
    p.wait_for_load_state("networkidle")
    shot(p)


# ================================================================ 6.0
module("TC_6.0", "宿舍管理", "測試宿舍、房間與床位資料維護與保護規則是否正常。", "published")


@case("宿舍：修改基本資料", "測試管理員修改宿舍說明。",
      ("進入宿舍與房床，點選「宿舍資料」", "", "開啟編輯面板"), ("修改說明後儲存", "說明＝整修完成", "宿舍卡片更新"))
def _(b, shot, ids):
    p = login(b, "admin")
    goto(p, "/admin/dorms")
    button(p, "宿舍資料").click()
    p.get_by_role("dialog").locator(".field", has_text="說明").locator("input").fill("整修完成")
    button(p, "儲存").click()
    text(p, "整修完成")
    shot(p)


@case("宿舍：啟用數量不得少於 3 棟", "測試同性別宿舍只剩 3 棟啟用時不可停用。",
      ("開啟男生宿舍編輯面板", "", "「停用」按鈕停用並顯示原因"))
def _(b, shot, ids):
    p = login(b, "admin")
    goto(p, "/admin/dorms")
    button(p, "宿舍資料").click()
    expect(p.get_by_role("dialog").get_by_role("button", name="停用")).to_be_disabled()
    text(p, "至少須有 3 棟啟用")
    shot(p)


@case("房間：新增房間並自動建立床位", "測試新增 4 人房。",
      ("點選新增房間", "房號 601、4 人房", "顯示新增成功並建立 4 張床"), ("切換到 6 樓", "6F", "看到 601 房"))
def _(b, shot, ids):
    p = login(b, "admin")
    goto(p, "/admin/dorms")
    button(p, "新增房間").click()
    p.get_by_role("dialog").locator("input").first.fill("601")
    p.get_by_role("dialog").get_by_role("button", name="新增", exact=True).click()
    text(p, "自動建立 4 張床")
    button(p, "6F").click()
    expect(p.locator(".room-tile", has_text="601")).to_be_visible()
    shot(p)


@case("房間：有學生入住不可停用", "測試已公布結果中有人入住的房間受保護。",
      ("點選有入住學生的房間", "已入住房間", "「維修」「停用」停用並顯示提示"))
def _(b, shot, ids):
    p = login(b, "admin")
    goto(p, "/admin/dorms")
    p.locator(".room-tile:has(i.on)").first.click()
    dialog = p.get_by_role("dialog")
    expect(dialog.get_by_role("button", name="維修")).to_be_disabled()
    expect(dialog.get_by_role("button", name="停用")).to_be_disabled()
    shot(p)


# ================================================================ 7.0
module("TC_7.0", "媒合作業管理", "測試申請審核、作業期程、正式媒合、分配狀態與操作紀錄是否正常。", "application")


@case("審核：核准申請", "測試管理員人工核准。",
      ("進入申請審核，篩選待審核", "狀態＝待審核", "列出待審核申請"), ("開啟第一筆並點選核准", "核准", "顯示已核准 1 筆"))
def _(b, shot):
    p = login(b, "admin")
    p.get_by_label("狀態").select_option("待審核")
    button(p, "審核").first.click()
    p.get_by_role("dialog").get_by_role("button", name="核准").click()
    text(p, "已核准 1 筆申請")
    shot(p)


@case("審核：駁回須填原因", "測試駁回的必填原因。",
      ("開啟待審核申請點選駁回", "", "「確認駁回」停用"), ("填寫原因後送出", "資料填寫不完整", "顯示已駁回 1 筆"))
def _(b, shot):
    p = login(b, "admin")
    p.get_by_label("狀態").select_option("待審核")
    button(p, "審核").first.click()
    p.get_by_role("dialog").get_by_role("button", name="駁回", exact=True).click()
    expect(button(p, "確認駁回")).to_be_disabled()
    button(p, "資料填寫不完整").click()
    shot(p, "填寫原因")
    button(p, "確認駁回").click()
    text(p, "已駁回 1 筆申請")
    shot(p)


@case("期程：不合理的期程無法儲存", "測試期程先後順序檢查。",
      ("將床位確認截止改為早於申請截止", "2020-01-01 00:00", "顯示錯誤且「儲存期程」停用"))
def _(b, shot):
    p = login(b, "admin")
    goto(p, "/admin/schedule")
    p.locator("input[type=datetime-local]").nth(4).fill("2020-01-01T00:00")
    expect(button(p, "儲存期程")).to_be_disabled()
    text(p, "須晚於「住宿申請截止」")
    shot(p)


@case("正式媒合：申請期間不可執行", "測試啟動前檢查。",
      ("申請期間進入正式媒合", "", "列出未通過項目且「開始正式媒合」停用"))
def _(b, shot):
    p = login(b, "admin")
    goto(p, "/admin/matching")
    text(p, "項未通過")
    expect(button(p, "開始正式媒合")).to_be_disabled()
    shot(p)


@case("正式媒合：執行、檢視報告並公布", "測試申請截止後的完整媒合作業。",
      ("重置為「可媒合」情境後進入正式媒合", "核准申請", "執行前檢查全部通過"),
      ("點選開始正式媒合", "最新版本", "批次完成並顯示品質報告"), ("點選公布結果並確認", "", "批次狀態改為「已公布」"))
def _(b, shot):
    reset("matching")
    p = login(b, "admin")
    goto(p, "/admin/matching")
    text(p, "全部通過")
    button(p, "開始正式媒合").click()
    expect(p.get_by_role("button", name="公布結果")).to_be_visible(timeout=120000)
    shot(p, "品質報告")
    button(p, "公布結果").click()
    button(p, "確認公布").click()
    text(p, "結果已於")
    shot(p)


@case("分配狀態：查詢與篩選", "測試分配狀態查詢。",
      ("進入分配狀態並篩選", "狀態＝待確認", "列出各學生宿舍、房號、床位與狀態"))
def _(b, shot):
    p = login(b, "admin")
    goto(p, "/admin/allocations")
    p.get_by_label("狀態").select_option("待確認")
    text(p, "已分配人數")
    shot(p)


@case("操作紀錄：依類型查詢", "測試重要操作留存紀錄。",
      ("進入操作紀錄並點選「正式媒合」", "操作類型＝正式媒合", "列出剛才的媒合與公布紀錄"))
def _(b, shot):
    p = login(b, "admin")
    goto(p, "/admin/logs")
    button(p, "正式媒合").last.click()
    expect(p.locator("tbody tr").first).to_be_visible()
    shot(p)


# ================================================================ 8.0
module("TC_8.0", "演算法與成效分析", "測試演算法版本、模擬資料、測試媒合、執行紀錄與滿意度統計是否正常。", "published")


@case("版本：建立新版本", "測試開發者建立演算法版本；已完成正式媒合的學年度不可再套用新版本。",
      ("進入演算法版本點選建立新版本", "115 學年度已公布", "目標學年度預設為 116 並顯示說明"),
      ("目標學年度改為 115 後建立", "v116.1、115 學年度", "對話框內顯示不得套用新版本"),
      ("目標學年度改回 116 後建立", "v116.1、116 學年度", "版本清單出現新版本"))
def _(b, shot, ids):
    p = login(b, "dev")
    p.get_by_role("button", name="建立新版本", exact=True).click()
    dialog = p.get_by_role("dialog")
    year = dialog.locator("input[type=number]")
    expect(year).to_have_value("116")
    dialog.locator("input").first.fill("v116.1")
    year.fill("115")
    dialog.get_by_role("button", name="建立", exact=True).click()
    expect(dialog.get_by_text("不得套用新版本")).to_be_visible()
    shot(p, "拒絕")
    year.fill("116")
    dialog.get_by_role("button", name="建立", exact=True).click()
    text(p, "v116.1 參數")
    shot(p)


@case("版本：已用於正式媒合者鎖定", "測試鎖定版本不可修改。",
      ("點選已用於正式媒合的版本", "v115.1", "顯示已鎖定且參數欄位停用"))
def _(b, shot, ids):
    p = login(b, "dev")
    p.locator(".role-opt", has_text="v115.1").click()
    text(p, "參數已鎖定")
    expect(p.locator(".param-row input").first).to_be_disabled()
    shot(p)


@case("模擬資料：產生資料集", "測試學生資料模擬。",
      ("進入測試媒合點選產生", "名稱＝均勻分布 90%", "資料集出現在清單"))
def _(b, shot, ids):
    p = login(b, "dev")
    goto(p, "/dev/test-runs")
    button(p, "產生").click()
    p.get_by_placeholder("例如 均勻分布 80%").fill("均勻分布 90%")
    button(p, "產生資料集").click()
    expect(p.locator(".role-opt", has_text="均勻分布 90%")).to_be_visible()
    shot(p)


@case("測試媒合：以模擬資料執行", "測試測試媒合與隨機分配對照。",
      ("選擇模擬資料集後點選開始測試媒合", "模擬：均勻分布 90%", "顯示品質報告與隨機分配對照"))
def _(b, shot, ids):
    p = login(b, "dev")
    goto(p, "/dev/test-runs")
    p.locator(".role-opt", has_text="均勻分布 90%").click()
    button(p, "開始測試媒合").click()
    expect(p.get_by_role("heading", name="測試結果")).to_be_visible(timeout=120000)
    shot(p, full=True)


@case("執行紀錄：查詢批次與參數", "測試媒合版本與執行紀錄查詢。",
      ("進入執行紀錄並開啟詳細", "測試媒合", "顯示品質報告與參數快照"))
def _(b, shot, ids):
    p = login(b, "dev")
    goto(p, "/dev/batches")
    button(p, "詳細").first.click()
    text(p, "參數快照")
    shot(p)


@case("滿意度統計：查看年度結果", "測試滿意度統計呈現。",
      ("進入滿意度統計", "115 學年度", "顯示滿意、不滿意與未填寫人數"))
def _(b, shot, ids):
    p = login(b, "dev")
    goto(p, "/dev/stats")
    text(p, "未填寫")
    shot(p)


# ================================================================ 執行
def publish_for_results(browser) -> list[str]:
    """準備「已公布」情境，回傳兩位同房有室友的學生學號。"""
    reset("matching")
    p = login(browser, "admin")
    token = p.evaluate("localStorage.getItem('dorm_token')")
    api = p.request
    auth = {"Authorization": f"Bearer {token}"}
    base = p.url.split("/admin")[0]
    batch = api.post(f"{base}/api/admin/matching", headers=auth).json()["batch_id"]
    for _ in range(120):
        if api.get(f"{base}/api/admin/matching/{batch}", headers=auth).json()["execution_status"] == "待公布":
            break
        p.wait_for_timeout(1000)
    assert api.post(f"{base}/api/admin/matching/{batch}/publish", headers=auth).ok
    rows = api.get(f"{base}/api/admin/allocations", headers=auth).json()["rows"]
    rooms = {}
    for r in rows:
        rooms.setdefault((r["dormitory_id"], r["room_number"]), []).append(r["student_id"])
    full = next(v for v in rooms.values() if len(v) == 4)
    p.context.close()
    return full[:2]


def main(selected: list[str]) -> None:
    SHOTS.mkdir(parents=True, exist_ok=True)
    previous = {m["code"]: m for m in json.loads(RESULT.read_text("utf8"))} if RESULT.exists() else {}
    out = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for m in MODULES:
            if selected and m["code"] not in selected:
                if m["code"] in previous:
                    out.append(previous[m["code"]])
                continue
            ids = publish_for_results(browser) if m["scenario"] == "published" else None
            if m["scenario"] == "application":
                reset("application")
            rows = []
            for c in m["cases"]:
                shots, opened = [], []

                def shot(page, label="", full=False, c=c, shots=shots):
                    page.wait_for_timeout(400)
                    name = f"{c['id']}{'_' + label if label else ''}.png"
                    page.screenshot(path=str(SHOTS / name), full_page=full)
                    shots.append(name)

                try:
                    c["fn"](browser, shot, *([ids] if ids else []))
                    ok, reason = True, ""
                except Exception as exc:
                    ok, reason = False, str(exc).strip().splitlines()[0]
                    traceback.print_exc()
                    opened = [pg for ctx in browser.contexts for pg in ctx.pages]
                    if opened:
                        opened[-1].screenshot(path=str(SHOTS / f"{c['id']}_fail.png"))
                for ctx in browser.contexts:
                    ctx.close()
                print(c["id"], "PASS" if ok else f"FAIL {reason}", flush=True)
                rows.append({k: c[k] for k in ("id", "name", "desc", "steps")}
                            | {"passed": ok, "reason": reason, "shots": shots,
                               "run_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")})
            out.append({k: m[k] for k in ("code", "name", "goal")} | {"cases": rows})
            RESULT.write_text(json.dumps(out + [v for k, v in previous.items()
                                                if k not in {o["code"] for o in out}],
                                         ensure_ascii=False, indent=1), "utf8")
        browser.close()
    RESULT.write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf8")
    total = [c for m in out for c in m["cases"]]
    print(f"通過 {sum(c['passed'] for c in total)} / {len(total)}")


if __name__ == "__main__":
    main(sys.argv[1:])
