# 校園宿舍適性配對與室友媒合系統

軟體工程期末專案。依 A（專案管理）、B（需求分析）、C（軟體設計）、D（物件設計）文件實作。

- **前端**：React 18 + Vite + TypeScript（學生端、宿舍管理員後台、開發者控制台）
- **後端**：FastAPI（Controller／Service／Repository）+ SQLAlchemy
- **資料庫**：PostgreSQL（正式資料在 `public`，測試媒合在 `sim` schema）
- **背景工作**：Redis + Celery Worker／Beat（正式／測試媒合、期限掃描）
- **入口**：Nginx（託管前端、轉發 `/api`）

- **組員在自己電腦開發、寫測試：看 [DEVELOPMENT.md](DEVELOPMENT.md)（一鍵安裝 `setup.ps1`／`setup.sh`）**
- 程式與文件的對照、媒合引擎做法、文件需要修正的地方：[docs/實作說明.md](docs/實作說明.md)

---

## 一、資料夾結構

```
├─ backend/            FastAPI 後端、媒合引擎、資料庫腳本、單元測試
│   ├─ app/            api（Controller）、services（業務規則）、repositories（SQL）、models、adapters（外部系統）
│   ├─ scripts/        init_db.py（建表／重置）、seed_demo.py（Demo 假資料）
│   └─ tests/          媒合引擎、驗證器、模擬器測試
├─ frontend/           React 前端（src/pages 依角色分 student／admin／dev）
├─ deploy/nginx.conf   Nginx 設定
├─ docs/               實作說明、ERD、架構圖、循序圖
├─ docker-compose.yml  db、redis、api、worker、beat、web 六個服務
├─ .env.example        給 docker compose 用（資料庫密碼、網站連接埠）
└─ backend/.env.example 後端設定（JWT、模擬帳號密碼…）
```

## 二、本機執行（Windows／Mac 用 Docker Desktop）

> 開發用最快的方式是執行 `setup.ps1`（Windows）或 `setup.sh`，詳見 [DEVELOPMENT.md](DEVELOPMENT.md)。以下是手動步驟。

需要：Docker Desktop。第一次：

```bash
cp .env.example .env
cp backend/.env.example backend/.env
# 編輯 backend/.env，把 JWT_SECRET 換成一組隨機長字串

docker compose up -d --build                                  # 第一次約需數分鐘
docker compose run --rm api python -m scripts.init_db --reset
docker compose run --rm api python -m scripts.seed_demo
```

打開 **http://localhost** 就能使用。API 文件在 http://localhost:8000/docs。

### 測試帳號

密碼由「模擬校內 Portal」驗證（設定在 `backend/.env` 的 `MOCK_*_PASSWORD`），本系統資料庫不存密碼。

| 身分 | 帳號 | 密碼 | 說明 |
|---|---|---|---|
| 學生 | `115000001` | `student123` | 申請期間情境下尚未申請，可示範申請與組隊 |
| 宿舍管理員 | `admin` | `admin123` | 審核、期程、正式媒合、分配狀態、統計 |
| 開發者 | `dev` | `dev123` | 演算法版本、測試媒合、執行紀錄 |

- 其他學生：任何 `115000001`～`115000300` 的學號，密碼都是 `student123`。
- 學號尾數**奇數為男、偶數為女**；組隊只能找同性別的同學（例如 115000001 可邀請 115000003、115000005）。
- `115000001`～`115000010` 在「申請期間」情境下不會有任何申請或隊伍，專門用來現場示範。
- 開頭是 `G`（已畢業）或 `X`（休學）的學號會被拒絕登入，例如 `G15000001`。

### Demo 情境與重置

```bash
# 重置成「申請期間」：組隊、申請都開放；約六成已核准、三成待審核
docker compose run --rm api python -m scripts.init_db --reset
docker compose run --rm api python -m scripts.seed_demo

# 重置成「可媒合」：申請已截止、全部審核完成，管理員可直接到「正式媒合」執行
docker compose run --rm api python -m scripts.init_db --reset
docker compose run --rm api python -m scripts.seed_demo --scenario matching

# 學生人數（預設 300，需少於總床位 750）
docker compose run --rm api python -m scripts.seed_demo --students 400
```

宿舍為男一舍、男二舍、男三舍、女一舍、女二舍、女三舍，每棟 5 層、每層 8 間（01–05 為 4 人房、06–07 為 2 人房、08 為 1 人房），共 750 床，一定多於學生人數。

**完整 Demo 流程**（申請期間情境）：學生 115000001 邀請 115000003、115000005 組隊 → 兩人登入同意 → 115000001 送出住宿申請 → 管理員審核 → 管理員到「作業期程」把住宿申請截止改到現在之前，並審核完所有待審核申請 → 「正式媒合」執行、檢視品質報告、公布 → 學生查看結果、確認床位、填滿意度。

### 前端開發模式（改程式後畫面即時更新）

```bash
cd frontend
npm install
npm run dev          # http://localhost:5173，/api 自動轉發到 http://localhost:8000
```

改了後端程式要重建：`docker compose up -d --build api worker beat`。

### 測試

```bash
docker compose exec api python -m pytest -q     # 媒合引擎、驗證器、模擬器單元測試
cd frontend && npm run build                    # 前端型別檢查＋打包
```

## 三、上傳到 GitHub

`.gitignore` 已排除 `.env`、`backend/.env`、`node_modules`、`dist`，**密碼與金鑰不會被上傳**。

```bash
git init
git add .
git status            # 確認清單裡沒有 .env、backend/.env、node_modules
git commit -m "第一版：前後端串接完成"
git branch -M main
git remote add origin https://github.com/<帳號>/<repo>.git
git push -u origin main
```

## 四、部署到伺服器（例如 i3 主機）

以下以 **Ubuntu 22.04／24.04** 為例；其他 Linux 只有安裝 Docker 的指令不同。

### 1. 安裝 Docker 與 Git（只需一次）

```bash
sudo apt update && sudo apt install -y git curl
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER        # 之後登出再登入，就不用每次打 sudo
docker compose version               # 確認有 Docker Compose v2
```

### 2. 取得程式並設定

```bash
git clone https://github.com/<帳號>/<repo>.git dorm
cd dorm
cp .env.example .env
cp backend/.env.example backend/.env
```

編輯兩個 `.env`（`nano .env`、`nano backend/.env`），**一定要改**：

| 檔案 | 設定 | 說明 |
|---|---|---|
| `backend/.env` | `JWT_SECRET` | 隨機長字串：`python3 -c "import secrets;print(secrets.token_urlsafe(48))"` |
| `.env` | `POSTGRES_PASSWORD` | 資料庫密碼，換成自己的 |
| `backend/.env` | `DATABASE_URL` | 把裡面的 `dorm:dorm@` 改成 `dorm:<上面的密碼>@` |
| `backend/.env` | `MOCK_*_PASSWORD` | Demo 帳號密碼，可依需要修改 |
| `.env` | `WEB_PORT` | 80 被其他程式占用時改成 8080 |

> 資料庫第一次啟動後才改 `POSTGRES_PASSWORD` 不會生效（密碼存在資料庫裡）。要改請先 `docker compose down -v` 清掉資料庫再啟動。

### 3. 啟動並建立資料

```bash
docker compose up -d --build
docker compose run --rm api python -m scripts.init_db --reset
docker compose run --rm api python -m scripts.seed_demo
docker compose ps                    # 六個服務都應該是 Up（db 會顯示 healthy）
```

### 4. 開放連線

```bash
sudo ufw allow 80/tcp                # 有啟用 ufw 防火牆時（WEB_PORT 改過就開對應的埠）
hostname -I                          # 查伺服器 IP
```

同網段的電腦打開 `http://<伺服器 IP>` 即可使用。所有服務都設了 `restart: unless-stopped`，**主機重開機後會自動啟動**。

### 5. 之後更新程式

```bash
cd dorm
git pull
docker compose up -d --build         # 資料庫資料會保留
```

### 6. 備份與還原資料庫

```bash
docker compose exec -T db pg_dump -U dorm dorm > backup_$(date +%F).sql       # 備份
docker compose exec -T db psql -U dorm dorm < backup_2026-12-15.sql            # 還原到空資料庫
```

### 7.（選用）HTTPS

校外要連線或需要 HTTPS 時，建議在前面再加一層反向代理（例如 Caddy 會自動申請憑證），或把憑證放進 `deploy/certs/` 並在 `deploy/nginx.conf` 加上 `listen 443 ssl` 區塊。Demo 用校內網路 HTTP 即可。

### 8.（選用）用自己的網域：Cloudflare Tunnel

不用開防火牆、不用固定 IP，HTTPS 由 Cloudflare 自動處理。cloudflared 以**獨立容器**跑在主機上（不屬於本專案），
一條 tunnel 可以同時服務主機上的多個系統，任何一個系統重建都不會中斷 tunnel。

1. Cloudflare 的 **Zero Trust → Networks → Tunnels → Create a tunnel**，類型選 **Cloudflared**，名稱用主機名稱（例如 `i3`）。
2. 安裝說明頁的指令裡有 `--token eyJ...`，**複製 `eyJ` 開頭的那串**（不用照它的指令安裝）。
3. **Public Hostname**：Subdomain `dorm`、Domain 選你的網域、Service Type `HTTP`、URL `localhost:80`。
4. 在主機上建立 `~/cloudflared/docker-compose.yml`：
   ```yaml
   services:
     cloudflared:
       image: cloudflare/cloudflared:latest
       restart: unless-stopped
       network_mode: host          # 用主機網路，才能連到 localhost 上的各個服務
       command: tunnel --no-autoupdate run
       env_file: .env
   ```
   同一個資料夾的 `.env` 寫入 `TUNNEL_TOKEN=eyJ...`（`chmod 600 .env`），然後 `cd ~/cloudflared && docker compose up -d`。
   `docker compose logs` 看到 `Registered tunnel connection` 就成功了。
5. 公開到網路上時，建議在本專案根目錄 `.env` 設 `SHOW_DEMO_ACCOUNTS=false`（登入頁不顯示 Demo 帳號），
   並把 `backend/.env` 的 `MOCK_ADMIN_PASSWORD`、`MOCK_DEV_PASSWORD` 改成別人猜不到的密碼，再 `docker compose up -d --build`。

之後同一台主機要再放其他系統，只要讓它用另一個埠跑起來，再到 Cloudflare 後台多加一筆 Public Hostname 指向 `localhost:<埠>`。

## 五、常見問題

| 狀況 | 處理 |
|---|---|
| `docker compose up` 說 80 埠被占用 | 在根目錄 `.env` 設 `WEB_PORT=8080`，改用 `http://<IP>:8080` |
| 登入後一陣子被登出 | JWT 有效時間由 `backend/.env` 的 `JWT_EXPIRE_MINUTES` 控制（預設 240 分鐘） |
| 想從頭重來 | `init_db --reset` 後重新 `seed_demo` |
| 正式媒合按鈕不能按 | 看「執行前檢查」列出的原因：申請期限要先截止、不能有待審核申請、本學年度不能已公布 |
| 測試媒合不能執行 | 每個學年度只能保留一個測試批次，先把上一個作廢 |
| 看服務日誌 | `docker compose logs -f api`（或 worker、web） |
| Windows 用 curl 送中文 JSON 失敗 | 命令列中文會被轉碼，改用 `/docs` 頁面或把 body 存成 UTF-8 檔再 `--data-binary @檔名` |
