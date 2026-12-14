# JURISAI Deployment Guide

## Environment Configuration

Copy `.env.example` to `.env` and configure production secrets before starting:

- `APP_ENV=production` / `FLASK_ENV=production`
- `SECRET_KEY`: unique >= 32-character random secret (`config.ProductionConfig.validate_security()` rejects weak defaults)
- `EXPOSE_DEV_OTP=false` (enforced by `config.validate_runtime_config()`)
- `CORS_ORIGINS`: comma-separated allowed origins (avoid `*` in production)
- `AI_PROVIDER`: `watsonx`, `fallback`, or `mock`

## WSGI Servers

- **Linux (Gunicorn):** `gunicorn -c gunicorn.conf.py wsgi:application` (or `./start.sh`)
- **Windows (Waitress):** `python wsgi.py` (or `.\start.ps1` / `start.bat`)

## Container Stack (Docker Compose + Nginx)

1. `Dockerfile` builds a multi-stage `python:3.12-slim` runtime image under non-root user `jurisai`.
2. `docker-compose.yml` provisions `web` + `nginx` (`deploy/nginx.conf`) with persistent named volumes `jurisai_db`, `jurisai_uploads`, and `jurisai_reports`.
3. `deploy/nginx.conf` disables proxy buffering on `/api/(v1/)?(cases/[^/]+|assistant)/chat/stream` so SSE streams flush immediately.

## Health Probes & Observability

- **Liveness:** `GET /api/health/live` -> `{"status": "alive"}`
- **Readiness:** `GET /api/health/ready` -> checks `SELECT 1` DB connectivity and writable storage directories (`200` ready / `503` degraded)
- **Metrics:** `GET /api/metrics` -> Prometheus counters (`jurisai_http_requests_total`, `jurisai_http_errors_total`) and latency histogram (`jurisai_http_request_duration_seconds`)

## Operations CLI (`manage.py`)

```bash
python manage.py check-config
python manage.py seed-kb
python manage.py cleanup-tokens
python manage.py backup-db --output backups/legal_aid.db
flask --app app db upgrade
```
