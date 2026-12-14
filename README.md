# JURISAI — Production Legal Aid Multi-Agent Platform

**JURISAI** is a full-stack, multi-agent legal aid and document intelligence platform powered by **IBM WatsonX** (`ibm/granite-4-h-small`) with deterministic offline/fallback support, hybrid RAG retrieval, security controls, observability, and containerized deployment.

---

## Quick Start

### Local Development / Windows WSGI (Waitress)
```powershell
copy .env.example .env
# Edit .env with SECRET_KEY and WatsonX settings (or set AI_PROVIDER=mock for offline dev)
py -m pip install -r requirements.txt
py manage.py seed-kb
.\start.ps1
```

### Linux / Production (Gunicorn)
```bash
cp .env.example .env
pip install -r requirements.txt
./start.sh
```

### Docker Compose (Web + Nginx Reverse Proxy)
```bash
cp .env.example .env
docker compose up -d --build
# Check health & metrics
curl http://127.0.0.1/api/health/ready
```

---

## Documentation Suite

- [ARCHITECTURE.md](ARCHITECTURE.md) — System architecture, blueprints, multi-agent pipeline, RAG, caching, and async tasks
- [DEPLOYMENT.md](DEPLOYMENT.md) — Docker, Gunicorn/Waitress, Nginx SSE reverse proxy, migrations, backups, and Kubernetes probes
- [SECURITY.md](SECURITY.md) — JWT revocation/refresh rotation, lockout, rate limiting, PII redaction, SAST, and OWASP hardening
- [CONTRIBUTING.md](CONTRIBUTING.md) — Development setup, linting, coverage gates (`>=85%`), and PR workflow

---

## Key Platform Capabilities

| Area | Highlights |
|------|------------|
| **Multi-Agent Legal Pipeline** | Intake, hybrid BM25 + TF-IDF RAG (`rag_agent`), legal advice, compliance auditor, contract reviewer, playbook benchmarking, document drafter, triage & urgency scorer |
| **Explainability & Grounding** | Step-level `agent_trace` (`GET /api/cases/<id>/trace`), citation verification (`POST /api/research/verify-citations`), and reversible PII redaction (`POST /api/tools/redact-pii`) |
| **Streaming & Async Jobs** | SSE token streaming (`/api/cases/<id>/chat/stream`, `/api/assistant/chat/stream`) and `ThreadPoolExecutor` async report generation (`/api/cases/<id>/report/async`) |
| **Security** | JWT `jti`/`iss`/`aud` validation, refresh rotation, account lockout, sliding-window rate limiter, CSP/HSTS headers, prompt-injection safety guard, upload magic-byte checks, audit logs |
| **Observability & Ops** | `/api/health/live`, `/api/health/ready`, Prometheus `/api/metrics`, OpenAPI spec `/api/openapi.json` + Swagger `/api/docs`, and `manage.py` CLI |
