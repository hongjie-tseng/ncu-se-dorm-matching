# 部署到伺服器

本機執行請看[專案 README](../README.md)。

以下以 **Ubuntu 22.04／24.04** 為例；其他 Linux 只有安裝 Docker 的指令不同。

## 1. 安裝 Docker 與 Git（只需一次）

```bash
sudo apt update && sudo apt install -y git curl
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER        # 之後登出再登入，就不用每次打 sudo
docker compose version               # 確認有 Docker Compose v2
```

## 2. 取得程式並設定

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

## 3. 啟動並建立資料

```bash
docker compose up -d --build
docker compose run --rm api python -m scripts.init_db --reset
docker compose run --rm api python -m scripts.seed_demo
docker compose ps                    # 六個服務都應該是 Up（db 會顯示 healthy）
```

## 4. 開放連線

```bash
sudo ufw allow 80/tcp                # 有啟用 ufw 防火牆時（WEB_PORT 改過就開對應的埠）
hostname -I                          # 查伺服器 IP
```

同網段的電腦打開 `http://<伺服器 IP>` 即可使用。所有服務都設了 `restart: unless-stopped`，**主機重開機後會自動啟動**。

## 5. 之後更新程式

```bash
cd dorm
git pull
docker compose up -d --build         # 資料庫資料會保留
```

## 6. 備份與還原資料庫

```bash
docker compose exec -T db pg_dump -U dorm dorm > backup_$(date +%F).sql       # 備份
docker compose exec -T db psql -U dorm dorm < backup_2026-12-15.sql            # 還原到空資料庫
```

## 7.（選用）HTTPS

校外要連線或需要 HTTPS 時，建議在前面再加一層反向代理（例如 Caddy 會自動申請憑證），或把憑證放進 `deploy/certs/` 並在 `deploy/nginx.conf` 加上 `listen 443 ssl` 區塊。Demo 用校內網路 HTTP 即可。

公開到網路上時，請把 `backend/.env` 的 `MOCK_*_PASSWORD` 改成別人猜不到的密碼，再執行 `docker compose up -d --build`。
