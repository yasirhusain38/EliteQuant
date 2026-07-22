# EliteQuant AI — start API + Web (Windows PowerShell)
# Usage:  powershell -ExecutionPolicy Bypass -File scripts\start_dev.ps1

$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $Root

Write-Host "=== EliteQuant AI dev start ===" -ForegroundColor Cyan

# Clear corrupted Next cache
$nextDir = Join-Path $Root "apps\web\.next"
if (Test-Path $nextDir) {
  Write-Host "Clearing apps/web/.next ..."
  Remove-Item -Recurse -Force $nextDir -ErrorAction SilentlyContinue
}

$py = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
  Write-Host "Creating venv..."
  python -m venv .venv
  & "$Root\.venv\Scripts\pip.exe" install -r requirements.txt
}

$env:PYTHONPATH = "packages;services/api"
$env:NEXT_PUBLIC_API_URL = "http://127.0.0.1:8000"

Write-Host "Starting API on :8000 ..."
Start-Process -FilePath $py -ArgumentList @(
  "-m", "uvicorn", "app.main:app",
  "--app-dir", "services/api",
  "--host", "127.0.0.1",
  "--port", "8000",
  "--reload"
) -WorkingDirectory $Root

Start-Sleep -Seconds 2

Write-Host "Starting Next.js on :3000 ..."
Set-Location (Join-Path $Root "apps\web")
if (-not (Test-Path "node_modules")) {
  npm install
}
$env:NEXT_PUBLIC_API_URL = "http://127.0.0.1:8000"
Start-Process -FilePath "npm" -ArgumentList @("run", "dev") -WorkingDirectory (Join-Path $Root "apps\web")

Write-Host ""
Write-Host "Open:  http://localhost:3000" -ForegroundColor Green
Write-Host "API:   http://127.0.0.1:8000/docs" -ForegroundColor Green
Write-Host "Live:  http://localhost:3000/live" -ForegroundColor Green
Write-Host "If charts fail: keep BOTH terminals running; hard-refresh browser (Ctrl+Shift+R)."
