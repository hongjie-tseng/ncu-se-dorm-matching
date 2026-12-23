# AGENTS.md：給 AI coding agent 的規則

「校園宿舍適性配對與室友媒合系統」（軟體工程期末專案）。回覆使用者請用**繁體中文**。
本機開發與寫測試見 `DEVELOPMENT.md`；部署見 `docs/DEPLOYMENT.md`；程式與文件對照、引擎做法、文件矛盾見 `docs/實作說明.md`。

## 指令

```bash
powershell -ExecutionPolicy Bypass -File setup.ps1             # 本機一鍵安裝（Mac／Linux／Git Bash：bash setup.sh）
docker compose exec api pytest -q                              # 全部測試（單元＋整合；整合測試用獨立的 dorm_test 資料庫）
docker compose up -d --build                                   # 全部服務；網站 http://localhost
docker compose up -d --build api worker beat                   # 改了後端後重建
docker compose run --rm api python -m scripts.init_db --reset  # 清空資料庫並建表
docker compose run --rm api python -m scripts.seed_demo [--scenario matching]
docker compose run --rm api python -m scripts.seed_history     # 過去學年度（預設 114）完整歷史資料，供年度切換與逐年比較
docker compose run --rm api python -m scripts.init_db          # 既有資料庫：同步興趣名稱（不清資料）
docker compose exec api python -m pytest -q                    # 後端單元測試
cd frontend && npm run dev                                     # 前端開發（5173，/api 轉發到 8000）
cd frontend && npm run build                                   # 前端型別檢查＋打包，改完前端必跑
```

測試帳號：學生 `115000001`／`student123`、管理員 `admin`／`admin123`、開發者 `dev`／`dev123`。

## 不可違反的規則

- **資料表結構必須照文件 B／C／D**：不可新增、刪除或修改 `app/models.py` 的欄位。需要額外資料時，用 ORM 唯讀屬性（`@property`）、relationship，或在 Service 查詢時組合。
- **分層**：Controller（`app/api/`）負責流程，放在 `with uow.transaction()` 裡；Service（`app/services/`）負責規則、**不可 commit**；Repository（`app/repositories/`）是唯一寫 SQL 的地方。
- **錯誤**：業務錯誤一律拋 `app.core.errors` 的 `BusinessError`／`NotFound`／`Forbidden`／`Conflict`（`code`、`message`、`hint`、`details`）。
- **狀態值**：使用 `app/core/enums.py`，不要寫死中文狀態字串（前端顯示除外）。
- **操作紀錄**：組隊狀態變更、審核、媒合、床位確認與放棄、期程設定，要在同一交易內 `OperationLogService.record`。
- **媒合引擎**（`app/services/matching/engine/`）是純函式庫：不存取資料庫、不用 random、同輸入同結果。
- **正式與測試隔離**：測試媒合只寫 `sim` schema；已公布的正式批次不可覆蓋或重跑。
- **密碼**：本系統不存密碼。Demo 帳密只在模擬 Portal（`app/adapters/mock_directory.py`＋`.env`）。
- **前端**：呼叫後端只用 `src/api.ts`；沿用 `components/ui.tsx` 與 `styles.css`，不要引入其他 UI 套件；業務判斷以後端為準。
- 文件沒定義的規則，先問使用者，不要自己發明。

## 已知陷阱

- `celery==5.4.*` 必須搭配 `kombu==5.4.*`，否則 worker 啟動失敗。
- 開發模式（根目錄 `.env` 有 `COMPOSE_FILE=...docker-compose.dev.yml`）下 `backend/` 直接掛進容器，存檔即生效；worker 用到的程式改完要 `docker compose restart worker beat`。沒有開發模式時（例如伺服器），改了 `backend/` 要 `docker compose up -d --build`。
- 新的整合測試放 `backend/tests/integration/`，使用 `conftest.py` 的 fixture（`as_student`、`as_admin`、`set_schedule`…），docstring 第一行寫 `TC_<模組>.0-<n> <名稱>`。
- Windows 上用 curl 送中文 JSON 會亂碼（後端回 `There was an error parsing the body`），改用 `--data-binary @utf8檔案`、`/docs` 或 Python。
- `GET /api/dev/batches` 預設只列正式批次，測試批次要加 `?mode=test`；正式與測試的 `batch_id` 各自編號。
- `seed_demo --scenario matching` 才能直接執行正式媒合；預設情境是申請期間。
- 通知與錯誤訊息中的時間用 `app.services.common.local_time()` 轉成台灣時間（UTC+8），不要直接 `strftime` 資料庫的 UTC 時間。
- 隨機分配對照組（`matching/baseline.py`）刻意放在 `engine/` 外；不要把 random 搬進引擎。
- 不要 commit `.env`、`backend/.env`。在使用者要求之前不要自己 commit 或 push。
