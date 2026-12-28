# 校園宿舍適性配對與室友媒合系統

**🎬 系統 Demo 影片（YouTube 播放清單）：<https://youtube.com/playlist?list=PLd02rclABo0U&si=HRmfNp4dfmOnZiEm>**

依學生的生活習慣、興趣與宿舍志願自動分配床位和室友的網頁系統，涵蓋「申請 → 媒合 → 確認 → 改善」的完整流程。
國立中央大學 115 學年度軟體工程期末專案，第七組。

![登入頁](docs/images/login.png)

## 解決什麼問題

宿舍床位多半依申請先後或抽籤決定，學生入住後才發現作息不合；想同住的 2～4 人隊伍又不能拆散，人工很難排進 1、2、4 人房。本系統把這件事變成可重現、可檢驗的媒合流程：

- **媒合效果可以量化**：同一份 300 人模擬資料，和「隨機挑室友」（執行 100 次取平均）相比：

  | 指標 | 媒合演算法 | 隨機分配 |
  |---|---|---|
  | 分到第一志願宿舍 | **80%** | 33% |
  | 室友平均相容度（0～1） | **0.35** | 0.21 |
  | 有不相容室友的房間 | **0 間** | 平均 18 間 |

  ![媒合成效比較](docs/images/comparison.png)

- **硬性限制一定成立**：性別分宿、房間容量、隊伍同房，分配結果由獨立的驗證器逐條檢查後才能公布。
- **結果可重現**：引擎不使用亂數，每次媒合都保存完整參數；同樣的輸入必定得到同樣的分配。

> 畫面與數據中的學生、申請與問卷都是系統模擬產生，不是真實學生資料。

## 功能

| 角色 | 主要功能 |
|---|---|
| 學生 | 個人或組隊申請、宿舍志願與偏好問卷、查看床位與室友、確認或放棄床位、滿意度回饋、站內通知 |
| 宿舍管理員 | 申請審核、作業期程、宿舍與房床管理、執行正式媒合並公布、分配狀態、操作紀錄、滿意度統計 |
| 開發者 | 演算法版本與參數、模擬資料產生、測試媒合（附隨機分配對照）、執行紀錄 |

| 學生：分配結果與室友 | 管理員：媒合品質報告 |
|---|---|
| ![分配結果](docs/images/student-result.png) | ![品質報告](docs/images/admin-matching.png) |
| **學生：組隊** | **管理員：宿舍與房床** |
| ![組隊](docs/images/student-team.png) | ![宿舍與房床](docs/images/admin-dorms.png) |

學生端支援手機操作：

<img src="docs/images/mobile-result.png" alt="手機版分配結果" width="260">

## 快速開始

只需要安裝並啟動 [Docker Desktop](https://www.docker.com/products/docker-desktop/)，不必另外安裝 Python、Node.js 或 PostgreSQL。

<!-- setup-start -->
在專案根目錄（有 `docker-compose.yml` 的資料夾）開啟終端機，執行其中一行：
<!-- setup-end -->

```powershell
# Windows（PowerShell）
powershell -ExecutionPolicy Bypass -File setup.ps1
```

```bash
# macOS／Linux
bash setup.sh
```

腳本會建立設定檔、建置並啟動六個服務、建立資料表並放入示範資料。第一次約需 5～10 分鐘，看到「完成！」後打開 **<http://localhost>**。
如果 80 埠被占用，腳本會改用 <http://localhost:8080>，實際網址以腳本最後顯示的為準。

### 測試帳號

| 角色 | 帳號 | 密碼 |
|---|---|---|
| 學生 | `115000001`（可用 `115000001`～`115000300`） | `student123` |
| 宿舍管理員 | `admin` | `admin123` |
| 開發者 | `dev` | `dev123` |

學號尾數奇數為男、偶數為女，只能和同性別的同學組隊。`115000001`～`115000010` 一開始沒有申請也沒有隊伍，適合操作示範。

### 建議的體驗路線

**直接看媒合結果（最快）**：把資料換成「申請已截止、全部審核完成」的情境。

```powershell
powershell -ExecutionPolicy Bypass -File setup.ps1 -Scenario matching    # macOS／Linux：bash setup.sh matching
```

1. 用 `admin` 登入 →「正式媒合」→「開始正式媒合」→ 查看品質報告 →「公布結果」。
2. 到「分配狀態」挑一位學生的學號，用該學號登入，查看床位與室友、確認入住、填寫滿意度。
3. 用 `dev` 登入 →「測試媒合」→ 產生模擬資料並執行，查看和隨機分配的比較。

**從申請開始**：重新執行不帶參數的 setup，用 `115000001` 邀請 `115000003` 組隊，再以 `115000003` 登入同意，最後由 `115000001` 送出申請、`admin` 審核。

重新執行 setup 會**清空並重建**示範資料。停止服務用 `docker compose down`，連資料一起刪除用 `docker compose down -v`。

### 常見問題

| 狀況 | 處理 |
|---|---|
| 顯示「Docker 沒有在執行」 | 開啟 Docker Desktop，等狀態變成 Engine running 再重試 |
| 8000 埠被占用 | 先關閉占用的程式；8000 是後端 API 使用的埠 |
| 5432 埠被占用（本機已有 PostgreSQL） | 在根目錄 `.env` 加一行 `DB_HOST_PORT=5433`，再執行一次 setup |
| 「開始正式媒合」不能按 | 看畫面上的「執行前檢查」；通常是申請還沒截止，可改用上面的 `matching` 情境 |
| 查看錯誤訊息 | `docker compose logs -f api`（媒合問題看 `worker`） |

## 系統架構

![系統架構圖](docs/diagrams/architecture.png)

| 層級 | 技術 |
|---|---|
| 前端 | React 18、TypeScript、Vite |
| 入口 | Nginx（託管前端、轉發 `/api`） |
| 後端 | FastAPI、SQLAlchemy 2，分為 Controller／Service／Repository 三層 |
| 背景工作 | Celery Worker／Beat、Redis（執行媒合、期限掃描） |
| 資料庫 | PostgreSQL 16 |
| 測試 | pytest、Vitest、Playwright、Locust |

啟動後可在 <http://localhost:8000/docs> 查看並試用 API。

### 設計重點

- **媒合引擎是純函式庫**：不存取資料庫、不用亂數，因此可以單獨測試，也能用模擬資料重跑比較。流程是先檢查房型是否足夠，再安排隊伍、依相容度補滿房間、依志願選宿舍，最後以交換改良結果。
- **正式與測試資料隔離**：測試媒合只寫入獨立的 `sim` schema，不會影響正式結果。
- **併發安全**：申請與組隊會依固定順序鎖定學生資料列，並以部分唯一索引保證每人每學年只有一筆有效申請。
- **可追溯**：審核、媒合、床位異動等操作都有紀錄，資料庫 trigger 禁止修改或刪除。
- **登入可替換**：系統不存密碼，示範環境使用模擬的校內 Portal，保留串接學校單一登入的介面。

演算法計分方式、文件與程式的對照見[實作說明](docs/實作說明.md)。

## 測試

| 類型 | 工具 | 結果 |
|---|---|---|
| 後端單元＋整合測試 | pytest | 154 項通過 |
| 前端單元測試 | Vitest | 15 項通過 |
| 功能測試個案（八大模組） | Playwright | 36 / 36 |
| 跨角色流程與端對端測試（含手機尺寸） | Playwright | 全部通過 |
| 壓力測試 | Locust | 300 人同時操作無失敗，P95 403 ms；400 人起開始逾時 |

壓力測試取自文件 F（單機 Docker 環境，每級 3 次、每次 90 秒）。瓶頸是單一後端程序與資料庫連線池。文件 F 的自動化測試數量為合併前的統計，因此比上表少。

```bash
docker compose exec api pytest -q          # 後端全部測試，使用獨立的測試資料庫

cd frontend                                # 前端測試，需要 Node.js 20 以上
npm install
npm test
```

<details>
<summary>瀏覽器測試（需要 Python 3.12 以上）</summary>

在專案根目錄執行，會另外啟動一套獨立環境（<http://localhost:8090>），不影響示範資料。請先跑過一次 setup。

```bash
pip install playwright
python -m playwright install chromium
docker compose -p dormtest -f docker-compose.yml -f e2e/docker-compose.test.yml up -d --build
python e2e/ui_cases.py        # 36 個功能測試個案
python e2e/flows.py           # 跨角色流程與端對端測試
python e2e/mobile.py          # 手機尺寸
docker compose -p dormtest -f docker-compose.yml -f e2e/docker-compose.test.yml down -v
```

截圖、錄影與結果會存到專案上一層的 `docs/F測試紀錄/`。

</details>

各段流程的錄影：
[登入與學籍驗證](https://youtu.be/h5fOckDvPs4)、
[組隊與申請](https://youtu.be/LsICnS0XI4A)、
[審核與通知](https://youtu.be/GVHtvgZwy70)、
[正式媒合與公布](https://youtu.be/ts6BA9D2PJo)、
[確認床位與滿意度](https://youtu.be/qcnuD-TcaGY)、
[測試媒合](https://youtu.be/JypvqYck1z8)、
[後台管理](https://youtu.be/Rya8lPB1ads)、
[完整申請與媒合流程](https://youtu.be/givslQGjyqc)、
[手機版](https://youtube.com/shorts/ObLdyjGqyKw)

## 專案結構

<!-- tree-start -->
```
├─ backend/              FastAPI 後端
│   ├─ app/              api、services（含 matching 媒合引擎）、repositories、models
│   ├─ scripts/          建立資料表、示範資料、歷史資料
│   ├─ tests/            單元與整合測試
│   └─ requirements.txt  後端相依套件
├─ frontend/             React 前端
│   └─ package.json      前端相依套件
├─ e2e/、loadtest/       瀏覽器測試、壓力測試
├─ deploy/               Nginx 設定
├─ docs/                 實作說明、部署說明、架構圖、ER 圖、循序圖
├─ docker-compose.yml    db、redis、api、worker、beat、web 六個服務
└─ setup.ps1、setup.sh   一鍵安裝
```
<!-- tree-end -->

延伸閱讀：[開發指南](DEVELOPMENT.md)、[部署到伺服器](docs/DEPLOYMENT.md)、[技術文件索引](docs/README.md)

## AI 協作

文件與程式開發過程使用 Claude Code，初期文件也用過 Gemini 與 GitHub Copilot。AI 負責產出初版，由組員審查、修正並以測試驗證。[AGENTS.md](AGENTS.md) 是給 AI 的開發規則。
