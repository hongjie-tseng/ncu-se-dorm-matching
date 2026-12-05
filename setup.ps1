# 本機開發環境一鍵安裝（Windows）
# 用法：在專案根目錄執行
#   powershell -ExecutionPolicy Bypass -File setup.ps1                      # 第一次安裝，或之後重灌 Demo 資料
#   powershell -ExecutionPolicy Bypass -File setup.ps1 -Scenario matching   # 資料改成「可直接執行正式媒合」
#   powershell -ExecutionPolicy Bypass -File setup.ps1 -Students 600        # 指定學生人數
# 需要：Docker Desktop（已啟動）
param([ValidateSet("application", "matching")][string]$Scenario = "application", [int]$Students = 300)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

function Step($msg) { Write-Host "`n==> $msg" -ForegroundColor Cyan }
# 一律用 UTF-8 讀寫：Windows PowerShell 5.1 預設用系統編碼（Big5）讀檔，中文註解會亂碼並吃掉換行
$Utf8NoBom = New-Object System.Text.UTF8Encoding($false)
function ReadText($path) { [IO.File]::ReadAllText((Join-Path $PSScriptRoot $path), [Text.Encoding]::UTF8) }
function WriteText($path, $text) { [IO.File]::WriteAllText((Join-Path $PSScriptRoot $path), ($text -replace "`r`n", "`n"), $Utf8NoBom) }

Step "檢查 Docker"
docker info *> $null
if ($LASTEXITCODE -ne 0) { Write-Host "Docker 沒有在執行，請先開啟 Docker Desktop 再重試。" -ForegroundColor Red; exit 1 }

Step "建立設定檔（已存在就保留）"
if (-not (Test-Path ".env")) {
    $port = 80
    if (Get-NetTCPConnection -LocalPort 80 -State Listen -ErrorAction SilentlyContinue) { $port = 8080 }
    $content = (ReadText ".env.example") -replace "(?m)^WEB_PORT=.*", "WEB_PORT=$port"
    # 開發模式：自動套用 docker-compose.dev.yml（Windows 的路徑分隔符號是分號）
    $content += "`n# 本機開發模式（伺服器上不要加這行）`nCOMPOSE_FILE=docker-compose.yml;docker-compose.dev.yml`n"
    WriteText ".env" $content
    Write-Host "已建立 .env（網站連接埠 $port）"
}
if (-not (Test-Path "backend\.env")) {
    $secret = -join ((48..57) + (65..90) + (97..122) | Get-Random -Count 48 | ForEach-Object { [char]$_ })
    $content = (ReadText "backend\.env.example") -replace "(?m)^JWT_SECRET=.*", "JWT_SECRET=$secret"
    WriteText "backend\.env" $content
    Write-Host "已建立 backend\.env"
}
if (-not ((ReadText "backend\.env") -match "(?m)^DATABASE_URL=")) {
    Write-Host "backend\.env 裡找不到 DATABASE_URL，請刪除 backend\.env 後重新執行本腳本。" -ForegroundColor Red; exit 1
}

Step "建置並啟動服務（第一次約需數分鐘）"
docker compose up -d --build
if ($LASTEXITCODE -ne 0) { exit 1 }

Step "建立資料表並放入 Demo 資料（情境：$Scenario，學生 $Students 位）"
docker compose run --rm api python -m scripts.init_db --reset
if ($LASTEXITCODE -ne 0) { exit 1 }
docker compose run --rm api python -m scripts.seed_demo --scenario $Scenario --students $Students
if ($LASTEXITCODE -ne 0) { exit 1 }
docker compose run --rm api python -m scripts.seed_history   # 114 學年度歷史資料（管理員切換年度、逐年比較用）
if ($LASTEXITCODE -ne 0) { exit 1 }

$port = [regex]::Match((ReadText ".env"), "(?m)^WEB_PORT=(\d+)").Groups[1].Value
$url = if ($port -eq "80") { "http://localhost" } else { "http://localhost:$port" }
Write-Host "`n完成！" -ForegroundColor Green
Write-Host "  網站      $url"
Write-Host "  API 文件  http://localhost:8000/docs"
Write-Host "  帳號      學生 115000001 / student123、管理員 admin / admin123、開發者 dev / dev123"
Write-Host "  跑測試    docker compose exec api pytest -q"
Write-Host "  說明      DEVELOPMENT.md"
