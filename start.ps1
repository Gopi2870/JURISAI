# JURISAI - Windows Production Startup Script
Write-Host ""
Write-Host " ==========================================" -ForegroundColor Cyan
Write-Host "  JURISAI - Legal Aid Multi-Agent System" -ForegroundColor Cyan
Write-Host "  Production WSGI Startup (Waitress)" -ForegroundColor Cyan
Write-Host " ==========================================" -ForegroundColor Cyan
Write-Host ""

if (-not (Test-Path ".env")) {
    Write-Host " ERROR: .env not found!" -ForegroundColor Red
    Write-Host " Copy .env.example to .env and configure SECRET_KEY & AI settings." -ForegroundColor Yellow
    exit 1
}

Write-Host " Verifying dependencies and configuration..." -ForegroundColor Yellow
& py -m pip install -r requirements.txt -q
& py manage.py check-config
if ($LASTEXITCODE -ne 0) { exit 1 }

Write-Host " Applying database migrations..." -ForegroundColor Yellow
& py -m flask --app app db upgrade

Write-Host " Starting Waitress WSGI server on http://127.0.0.1:5000 ..." -ForegroundColor Green
& py wsgi.py
