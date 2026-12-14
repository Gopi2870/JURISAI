@echo off
title JURISAI Legal Aid System (WSGI Production)
echo.
echo  ==========================================
echo   JURISAI - Legal Aid Multi-Agent System
echo   Production WSGI Startup (Waitress)
echo  ==========================================
echo.

if not exist ".env" (
    echo  ERROR: .env not found. Copy .env.example to .env and configure environment variables.
    exit /b 1
)

echo  Installing/verifying dependencies...
py -m pip install -r requirements.txt -q

echo  Validating configuration...
py manage.py check-config
if errorlevel 1 exit /b 1

echo  Applying database migrations...
py -m flask --app app db upgrade

echo  Starting Waitress WSGI server at http://127.0.0.1:5000 ...
py wsgi.py
