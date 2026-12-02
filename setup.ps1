# 本機開發環境一鍵安裝（Windows）
# 用法：在專案根目錄執行
#   powershell -ExecutionPolicy Bypass -File setup.ps1            # 第一次安裝，或之後重灌 Demo 資料
#   powershell -ExecutionPolicy Bypass -File setup.ps1 -Scenario matching   # 資料改成「可直接執行正式媒合」
# 需要：Docker Desktop（已啟動）
param([ValidateSet("application", "matching")][string]$Scenario = "application", [int]$Students = 300)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

function Step($msg) { Write-Host "`n==> $msg" -ForegroundColor Cyan }

Step "檢查 Docker"
docker info *> $null
if ($LASTEXITCODE -ne 0) { Write-Host "Docker 沒有在執行，請先開啟 Docker Desktop 再重試。" -ForegroundColor Red; exit 1 }

Step "建立設定檔（已存在就保留）"
if (-not (Test-Path ".env")) {
    $port = 80
    if (Get-NetTCPConnection -LocalPort 80 -State Listen -ErrorAction SilentlyContinue) { $port = 8080 }
    $content = (Get-Content ".env.example" -Raw) -replace "(?m)^WEB_PORT=.*", "WEB_PORT=$port"
    # 開發模式：自動套用 docker-compose.dev.yml（Windows 的路徑分隔符號是分號）
    $content += "`n# 本機開發模式（伺服器上不要加這行）`nCOMPOSE_FILE=docker-compose.yml;docker-compose.dev.yml`n"
    [IO.File]::WriteAllText("$PWD\.env", ($content -replace "`r`n", "`n"))
    Write-Host "已建立 .env（網站連接埠 $port）"
}
if (-not (Test-Path "backend\.env")) {
    $secret = -join ((48..57) + (65..90) + (97..122) | Get-Random -Count 48 | ForEach-Object { [char]$_ })
    $content = (Get-Content "backend\.env.example" -Raw) -replace "(?m)^JWT_SECRET=.*", "JWT_SECRET=$secret"
    [IO.File]::WriteAllText("$PWD\backend\.env", ($content -replace "`r`n", "`n"))
    Write-Host "已建立 backend\.env"
}

Step "建置並啟動服務（第一次約需數分鐘）"
docker compose up -d --build
if ($LASTEXITCODE -ne 0) { exit 1 }

Step "建立資料表並放入 Demo 資料（情境：$Scenario，學生 $Students 位）"
docker compose run --rm api python -m scripts.init_db --reset
docker compose run --rm api python -m scripts.seed_demo --scenario $Scenario --students $Students
if ($LASTEXITCODE -ne 0) { exit 1 }

$port = (Select-String -Path ".env" -Pattern "^WEB_PORT=(\d+)").Matches[0].Groups[1].Value
$url = if ($port -eq "80") { "http://localhost" } else { "http://localhost:$port" }
Write-Host "`n完成！" -ForegroundColor Green
Write-Host "  網站      $url"
Write-Host "  API 文件  http://localhost:8000/docs"
Write-Host "  帳號      學生 115000001 / student123、管理員 admin / admin123、開發者 dev / dev123"
Write-Host "  跑測試    docker compose exec api pytest -q"
Write-Host "  說明      DEVELOPMENT.md"
