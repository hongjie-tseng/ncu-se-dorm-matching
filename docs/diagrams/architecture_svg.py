"""產生系統架構圖（固定座標 SVG → PNG）。

媒合引擎收進 Service 層的「7.0／8.0 媒合作業套件」，不再單獨畫成一層。
用法：python architecture_svg.py && rsvg-convert -z 2 architecture.svg -o architecture.png
"""
FONT = "Noto Sans CJK TC, Noto Sans CJK, sans-serif"
out: list[str] = []


def rect(x, y, w, h, fill="#fff", stroke="#555", rx=8, dash=None, sw=1.4):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" stroke="{stroke}" '
               f'stroke-width="{sw}"{d}/>')


def text(x, y, s, size=14, weight="normal", anchor="middle", color="#222"):
    for i, line in enumerate(s.split("\n")):
        out.append(f'<text x="{x}" y="{y + i * (size + 4)}" font-size="{size}" font-weight="{weight}" '
                   f'text-anchor="{anchor}" fill="{color}" font-family="{FONT}">{line}</text>')


def box(x, y, w, h, s, fill="#fff", stroke="#555", size=13, weight="normal"):
    rect(x, y, w, h, fill, stroke)
    n = s.count("\n") + 1
    text(x + w / 2, y + h / 2 - (n - 1) * (size + 4) / 2 + size / 3, s, size, weight)


def layer(x, y, w, h, title, fill, stroke):
    rect(x, y, w, h, fill, stroke, rx=12, sw=1.8)
    text(x + 14, y + 22, title, 15, "bold", "start", stroke)


def cyl(x, y, w, h, s, fill="#fff"):
    e = 10
    out.append(f'<path d="M{x},{y + e} a{w / 2},{e} 0 0,0 {w},0 a{w / 2},{e} 0 0,0 {-w},0 v{h - 2 * e} '
               f'a{w / 2},{e} 0 0,0 {w},0 v{-(h - 2 * e)}" fill="{fill}" stroke="#555" stroke-width="1.4"/>')
    n = s.count("\n") + 1
    text(x + w / 2, y + h / 2 - (n - 1) * 9 + 10, s, 13)


def arrow(x1, y1, x2, y2, label=None, dash=None, lx=None, ly=None, anchor="start"):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    out.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="#444" stroke-width="1.6"{d} '
               f'marker-end="url(#a)"/>')
    if label:
        text(lx if lx is not None else (x1 + x2) / 2 + 8, ly if ly is not None else (y1 + y2) / 2 + 4,
             label, 12, "normal", anchor, "#444")


def path(d, label=None, lx=0, ly=0, dash=None, anchor="start"):
    da = f' stroke-dasharray="{dash}"' if dash else ""
    out.append(f'<path d="{d}" fill="none" stroke="#444" stroke-width="1.6"{da} marker-end="url(#a)"/>')
    if label:
        text(lx, ly, label, 12, "normal", anchor, "#444")


W, H = 1640, 1320

# ---------------------------------------------------------------- 1 使用者
layer(20, 15, 1600, 80, "使用者角色", "#FFF6D5", "#B8901A")
for i, s in enumerate(["學生（申請人／受邀成員）", "宿舍管理員", "開發者"]):
    box(330 + i * 340, 40, 260, 40, s, "#fff", "#B8901A")

# ---------------------------------------------------------------- 2 前端
layer(20, 115, 1600, 90, "前端層：React + Vite 單一 SPA（依角色三組路由）", "#E3F0FF", "#3F6FB5")
for i, s in enumerate(["學生端路由  2.1–5.1", "管理員後台路由  6.1–7.5、8.4", "開發者控制台路由  8.1–8.5"]):
    box(330 + i * 340, 145, 260, 44, s, "#fff", "#3F6FB5")
    arrow(460 + i * 340, 80, 460 + i * 340, 143)

# ---------------------------------------------------------------- 3 入口
layer(20, 230, 1600, 90, "入口與安全層", "#E4F5E4", "#2F8A43")
box(420, 258, 330, 46, "Nginx：SSL 終止／前端靜態檔／反向代理", "#fff", "#2F8A43")
box(860, 258, 380, 46, "FastAPI Middleware：JWT 驗證／RBAC／Rate Limit／CORS", "#fff", "#2F8A43")
arrow(800, 205, 800, 228, "HTTPS／REST", lx=812, ly=222)
arrow(750, 281, 858, 281)

# ---------------------------------------------------------------- 4 後端
layer(20, 345, 1600, 655, "後端應用服務層（FastAPI；Celery Worker 執行同一套程式）", "#FFF9EC", "#C27C1B")
box(45, 380, 1240, 64, "Controller 層：負責「流程」　/auth　/applications　/teams　/results　/notifications　/admin/*　/dev/*　/stats\n"
    "一個使用案例 ＝ 一個 Unit of Work 交易，依序呼叫下方可重用的 Service；Controller 不寫 SQL、不寫規則",
    "#FFE9C2", "#C27C1B", 13)
arrow(1050, 320, 1050, 378)
arrow(665, 444, 665, 476, "依序呼叫（同一交易）", lx=677, ly=466)

rect(45, 478, 1240, 420, "#ffffff", "#C27C1B", rx=10, sw=1.6)
text(60, 500, "Service 層：負責「規則」— 每個 Service 只做一件事，可被多個 Controller／背景任務重複使用", 14, "bold", "start", "#C27C1B")

rect(62, 512, 1206, 84, "#fafafa", "#999", rx=8, dash="5,4")
text(74, 530, "共用 Service", 12, "bold", "start", "#666")
for i, s in enumerate(["ScheduleService\n期程檢查 ensure_phase", "EligibilityService\n學籍／有效申請／隊伍／性別",
                       "NotificationService\n各通知事件", "OperationLogService\n操作紀錄（只可新增）"]):
    box(80 + i * 296, 538, 276, 50, s)

rect(62, 606, 1206, 84, "#fafafa", "#999", rx=8, dash="5,4")
text(74, 624, "功能模組 Service", 12, "bold", "start", "#666")
for i, s in enumerate(["1.0 Auth", "2.0 Application", "3.0 Team\n狀態機", "4.0 Result\n室友隱私 DTO",
                       "6.0 Dormitory", "7.0 Review／\nAllocationQuery", "8.0 Version／\nStats"]):
    box(80 + i * 168, 632, 156, 50, s)

rect(62, 700, 1206, 186, "#F1E8FB", "#7D4FB8", rx=8, sw=1.6)
text(74, 720, "7.0／8.0 媒合作業套件（matching）— 媒合引擎屬於本套件內部元件，由 Controller 或 Celery Worker 呼叫", 13, "bold", "start", "#7D4FB8")
box(90, 755, 250, 60, "學生資料模擬（8.5）\nStudentDataSimulator", "#fff", "#7D4FB8")
box(440, 745, 300, 80, "MatchingJobService\n前置檢查／建立批次\n公布／作廢", "#fff", "#7D4FB8")
box(850, 735, 260, 58, "媒合引擎\n貪婪分步＋兩兩交換改良", "#fff", "#7D4FB8")
box(850, 808, 260, 58, "ResultValidator\n獨立重驗硬性限制", "#fff", "#7D4FB8")
arrow(340, 785, 438, 785, "模擬資料集", lx=389, ly=777, anchor="middle")
arrow(740, 772, 848, 764)
arrow(740, 800, 848, 834)
text(1130, 760, "不存取資料庫", 11, "normal", "start", "#7D4FB8")
text(1130, 776, "不使用隨機數", 11, "normal", "start", "#7D4FB8")

arrow(665, 898, 665, 928, "資料存取", lx=677, ly=918)
box(45, 930, 1240, 50, "Repository 層（SQLAlchemy ORM）：所有 SQL 的唯一入口；交易由 Controller 的 Unit of Work 控制",
    "#FFE9C2", "#C27C1B", 13)

rect(1310, 380, 292, 300, "#fafafa", "#999", rx=8, dash="5,4")
text(1322, 400, "非同步執行", 12, "bold", "start", "#666")
box(1328, 416, 256, 68, "Celery Worker\nMatchingTask：run_matching\nDeadlineScanTask：逾期掃描", "#fff")
box(1420, 590, 168, 72, "Celery Beat\n（單一實例）\n逾期掃描、提醒", "#fff")

# Worker → Service 層：背景任務以自己的 Unit of Work 呼叫「同一套」Service（實線）
arrow(1328, 462, 1287, 500)
text(1276, 504, "Worker 以自己的 Unit of Work 呼叫同一套 Service", 12, "normal", "end", "#444")

# ---------------------------------------------------------------- 5 資料
layer(20, 1025, 1600, 165, "資料與持久層", "#FDE7E7", "#B84040")
cyl(70, 1052, 420, 120, "PostgreSQL\npublic：正式資料\nsim：測試批次與結果、模擬資料集")
cyl(1346, 1052, 250, 120, "Redis\nCelery broker\nRate Limit 計數")
arrow(280, 980, 280, 1050)
# 派發任務：Controller → Redis（獨立通道 x=1298）
path("M1285,430 L1298,430 L1298,1112 L1344,1112", "派發", 1304, 1000, dash="6,4")
# Redis → Worker（通道 x=1370）
path("M1370,1054 L1370,486", "取任務", 1376, 560, dash="6,4")
# Beat → Redis（通道 x=1504）
path("M1504,662 L1504,1050", "定時派發", 1510, 760, dash="6,4")

# ---------------------------------------------------------------- 6 外部
layer(20, 1205, 1600, 100, "外部服務介接（經 Adapter 呼叫）", "#EEEEEE", "#777")
box(330, 1232, 300, 56, "校內 Portal OAuth 2.0／SSO\n← 1.0 Auth", "#fff", "#777", 12)
box(670, 1232, 300, 56, "校務系統 學籍 API\n← EligibilityService", "#fff", "#777", 12)
box(1010, 1232, 300, 56, "Email SMTP（選配）\n← NotificationService", "#fff", "#777", 12)

svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">'
       '<defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
       'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#444"/></marker></defs>'
       f'<rect width="{W}" height="{H}" fill="white"/>' + "".join(out) + "</svg>")
open("architecture.svg", "w", encoding="utf-8").write(svg)
print("architecture.svg written")
