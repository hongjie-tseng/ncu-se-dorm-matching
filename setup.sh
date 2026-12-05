#!/usr/bin/env bash
# 本機開發環境一鍵安裝（Mac／Linux／Windows 的 Git Bash）
# 用法：在專案根目錄執行
#   bash setup.sh                      # 第一次安裝，或之後重灌 Demo 資料
#   bash setup.sh matching             # 資料改成「可直接執行正式媒合」
#   bash setup.sh application 400      # 指定學生人數
# 需要：Docker Desktop（或 Docker Engine）已啟動
set -euo pipefail
cd "$(dirname "$0")"
SCENARIO="${1:-application}"
STUDENTS="${2:-300}"
step() { printf '\n\033[36m==> %s\033[0m\n' "$1"; }

step "檢查 Docker"
docker info >/dev/null 2>&1 || { echo "Docker 沒有在執行，請先開啟 Docker 再重試。"; exit 1; }

step "建立設定檔（已存在就保留）"
if [ ! -f .env ]; then
  port=80
  if (exec 3<>/dev/tcp/127.0.0.1/80) 2>/dev/null; then port=8080; fi
  # Windows（Git Bash）的 docker 用分號分隔 COMPOSE_FILE，其他系統用冒號
  case "$(uname -s)" in MINGW*|MSYS*|CYGWIN*) sep=";" ;; *) sep=":" ;; esac
  sed "s/^WEB_PORT=.*/WEB_PORT=$port/" .env.example > .env
  printf '\n# 本機開發模式（伺服器上不要加這行）\nCOMPOSE_FILE=docker-compose.yml%sdocker-compose.dev.yml\n' "$sep" >> .env
  echo "已建立 .env（網站連接埠 $port）"
fi
if [ ! -f backend/.env ]; then
  # 用 od 讀固定長度（tr | head 的寫法在 pipefail 下會因 SIGPIPE 中斷腳本）
  secret=$(od -An -N36 -tx1 /dev/urandom | tr -d ' \n')
  sed "s|^JWT_SECRET=.*|JWT_SECRET=$secret|" backend/.env.example > backend/.env
  echo "已建立 backend/.env"
fi

step "建置並啟動服務（第一次約需數分鐘）"
docker compose up -d --build

step "建立資料表並放入 Demo 資料（情境：$SCENARIO，學生 $STUDENTS 位）"
docker compose run --rm api python -m scripts.init_db --reset
docker compose run --rm api python -m scripts.seed_demo --scenario "$SCENARIO" --students "$STUDENTS"
docker compose run --rm api python -m scripts.seed_history   # 114 學年度歷史資料（管理員切換年度、逐年比較用）

port=$(grep -E '^WEB_PORT=' .env | cut -d= -f2)
url="http://localhost"; [ "$port" != "80" ] && url="http://localhost:$port"
printf '\n\033[32m完成！\033[0m\n'
echo "  網站      $url"
echo "  API 文件  http://localhost:8000/docs"
echo "  帳號      學生 115000001 / student123、管理員 admin / admin123、開發者 dev / dev123"
echo "  跑測試    docker compose exec api pytest -q"
echo "  說明      DEVELOPMENT.md"
