# 組員開發指南（本機環境）

在自己的電腦上把整套系統跑起來，用來開發與撰寫測試。只需要 **Docker Desktop**；不用另外安裝 Python 或 PostgreSQL。

## 一、一鍵安裝

先開啟 Docker Desktop，在專案根目錄執行：

```powershell
# Windows（PowerShell）
powershell -ExecutionPolicy Bypass -File setup.ps1
```

```bash
# Mac／Linux／Windows 的 Git Bash
bash setup.sh
```

腳本會：建立 `.env` 與 `backend/.env`（JWT 金鑰自動產生）→ 建置並啟動所有服務 → 建立資料表 → 放入 Demo 資料。
第一次約需 5～10 分鐘，之後重跑只要幾十秒。80 埠被占用時會自動改用 8080。

完成後：

| 項目 | 網址或指令 |
|---|---|
| 網站 | http://localhost（或 http://localhost:8080） |
| API 文件（可直接試打 API） | http://localhost:8000/docs |
| 資料庫（DBeaver、pgAdmin 等） | `localhost:5432`，資料庫 `dorm`，帳號 `dorm`，密碼見根目錄 `.env` 的 `POSTGRES_PASSWORD`（預設 `dorm`） |

## 二、帳號密碼

密碼由「模擬校內 Portal」驗證，設定在 `backend/.env`；本系統資料庫不存密碼。

| 身分 | 帳號 | 密碼 |
|---|---|---|
| 學生 | `115000001`～`115000300`（任一學號） | `student123` |
| 宿舍管理員 | `admin` | `admin123` |
| 開發者 | `dev` | `dev123` |

- 學號尾數**奇數為男、偶數為女**，組隊只能找同性別的同學。
- `115000001`～`115000010` 在「申請期間」情境下沒有任何申請或隊伍，適合手動測試申請與組隊。
- `G` 開頭（已畢業）、`X` 開頭（休學）的學號會被拒絕登入，例如 `G15000001`。

## 三、Demo 資料重來

```powershell
powershell -ExecutionPolicy Bypass -File setup.ps1                     # 申請期間（預設）
powershell -ExecutionPolicy Bypass -File setup.ps1 -Scenario matching  # 申請已截止、全部審核完，可直接正式媒合
powershell -ExecutionPolicy Bypass -File setup.ps1 -Students 600       # 指定學生人數（建議 700 以內）
```

Git Bash：`bash setup.sh`、`bash setup.sh matching`、`bash setup.sh application 600`。

設定檔已存在時不會覆蓋，只會重建資料。

## 四、開發模式

安裝腳本會在根目錄 `.env` 加上 `COMPOSE_FILE=...docker-compose.dev.yml`，所以 `docker compose` 指令都會自動用開發模式：

- **後端程式碼直接掛進容器**：改 `backend/` 底下的程式或測試，存檔就生效，**不用重建**。
  - api 會自動重新載入。
  - 改了媒合引擎、Celery 任務等 worker 用到的程式：`docker compose restart worker beat`
  - 改了 `requirements.txt`：`docker compose up -d --build`
- **前端**：網站（http://localhost）跑的是打包後的版本，改了前端要 `docker compose up -d --build web`。
  想要存檔即時更新，另外開前端開發伺服器（需要 Node.js 20 以上）：
  ```bash
  cd frontend
  npm install
  npm run dev        # http://localhost:5173，/api 自動轉到後端
  ```

## 五、寫測試

### 執行

```bash
docker compose exec api pytest -q                          # 全部（單元＋整合，約 15 秒）
docker compose exec api pytest -q tests/integration        # 只跑整合測試
docker compose exec api pytest -q -k team                  # 只跑名稱含 team 的測試
docker compose exec api pytest -v tests/integration/test_examples.py::test_team_reject_cancels
```

### 測試的種類與位置

| 種類 | 位置 | 說明 |
|---|---|---|
| 單元測試 | `backend/tests/test_*.py`、`backend/tests/unit/` | 媒合引擎、驗證器、模擬器與各分層，不需要資料庫 |
| 整合測試 | `backend/tests/integration/` | 透過 API 測業務規則，使用**獨立的 `dorm_test` 資料庫**，不會動到你的 Demo 資料 |
| 前端測試 | `frontend/src/__tests__/` | Vitest：`cd frontend && npm install && npm test` |
| 瀏覽器測試、壓力測試 | `e2e/`、`loadtest/` | Playwright、Locust，在獨立的 `dormtest` 環境執行，步驟見 README「測試」 |

### 新增一個整合測試

1. 在 `backend/tests/integration/` 新增 `test_<模組>.py`，例如 `test_team.py`。
2. 參考 `test_examples.py`，用現成的 fixture：

```python
from tests.integration.conftest import submit_application, approve_all, set_schedule


def test_member_cannot_apply_alone(as_student):
    """TC_3.0-4 組隊：已同意加入隊伍的成員不能再個人申請"""
    team = as_student("115000001").post("/teams", {"member_student_ids": ["115000003"]}).json()
    as_student("115000003").post(f"/teams/{team['team_application_id']}/reply", {"accept": True})

    r = as_student("115000003").get("/applications/eligibility")
    assert r.status_code == 403
    assert r.json()["code"] == "NOT_TEAM_LEADER"
```

可用的 fixture 與工具（定義在 `tests/integration/conftest.py`）：

| 名稱 | 用途 |
|---|---|
| `as_student("學號")` | 以該學生登入，回傳可呼叫 `.get/.post/.put/.patch(路徑, json)` 的物件（路徑不用加 `/api`） |
| `as_admin`、`as_dev` | 以管理員、開發者登入 |
| `anon` | 未登入（測 401） |
| `submit_application(api)` | 用合法內容送出住宿申請 |
| `application_body(api)` | 取得一份合法的申請內容，可修改後自己送出（測錯誤情況） |
| `approve_all(as_admin)` | 核准所有待審核申請 |
| `set_schedule(as_admin, "closed")` | 期程改成申請已截止，可執行正式媒合（`"application"` 改回申請期間） |

- 每個測試開始前資料庫都會重建，並放好 6 棟宿舍、申請期間的期程、演算法版本；**學生在第一次登入時自動建立**。
- 正式媒合在測試中是**同步執行**的，`POST /admin/matching` 回來後批次就已經是「待公布」。
- 測試函式 docstring 第一行寫 `TC_<模組>.0-<n> <名稱>`，F 測試報告直接引用。

## 六、常用指令

| 目的 | 指令 |
|---|---|
| 看服務狀態 | `docker compose ps` |
| 看後端日誌 | `docker compose logs -f api`（媒合問題看 `worker`） |
| 停止所有服務 | `docker compose down`（資料保留） |
| 連資料一起清掉 | `docker compose down -v`，之後重跑 setup |
| 進資料庫下 SQL | `docker compose exec db psql -U dorm -d dorm` |
| 拉最新程式 | `git pull`，再視情況 `docker compose up -d --build` |

## 七、常見問題

| 狀況 | 處理 |
|---|---|
| `Docker 沒有在執行` | 先開 Docker Desktop，等左下角顯示 Engine running |
| 80 埠被占用 | setup 會自動改 8080；或自己在根目錄 `.env` 改 `WEB_PORT` |
| 5432 或 8000 埠被占用 | 你電腦上已經有 PostgreSQL 或其他服務，先關掉它，或改 `docker-compose.dev.yml` 的埠號 |
| 改了後端程式沒反應 | 確認根目錄 `.env` 有 `COMPOSE_FILE=...docker-compose.dev.yml` 這行，然後 `docker compose up -d` |
| 登入後被登出 | 預設 240 分鐘過期，可改 `backend/.env` 的 `JWT_EXPIRE_MINUTES` |
| Windows 用 curl 送中文 JSON 失敗 | 改用 http://localhost:8000/docs 或 pytest |
