# Changelog

All notable changes to **JURISAI** are documented in this file.

## [1.0.0] - 2026-12-14

### Phase 1 — Bug Fixes & Code Quality (PR #1–#10)
- CI pipeline (`flake8`, `pytest`), auth bugfixes, IDOR/validation hardening, PDF formatting fixes, frontend JS fixes, WatsonX retry/error handling, orchestrator context fixes, and document parser hardening.

### Phase 2 — Backend Architecture (PR #11–#20)
- Environment config hierarchy (`BaseConfig`/`DevelopmentConfig`/`TestingConfig`/`ProductionConfig`), modular Flask blueprints (`routes/*`), bounded LRU/TTL `SessionStore`, storage/notification services, structured JSON request-ID logging, and `services/agent_pipeline.py`.

### Phase 3 — Frontend Improvements (PR #21–#30)
- Modular ES6 JS modules (`static/js/*`), profile management, session validation, enhanced chat & report viewer UX, document & admin dashboards, WCAG accessibility attributes, and `node --test` frontend CI suite.

### Phase 4 — Database & API Development (PR #31–#40)
- Alembic migrations (`Flask-Migrate`), FK/filter indexes & SQLite WAL/FK pragmas, `CaseNote` & `AuditLog` models, standardized pagination/sorting, structured `{error, code}` validation layer, knowledge & document APIs, OpenAPI 3.0 `/api/openapi.json` + `/api/docs`, and `/api/v1/*` prefix middleware.

### Phase 5 — Security & Authentication (PR #41–#50)
- JWT `jti`/`iss`/`aud` claims & revocation (`RevokedToken`), refresh token rotation, account lockout & OTP attempt limits, sliding-window rate limiter, CSP/HSTS security headers, upload magic-byte inspection, hardened OAuth & email verification, prompt-injection safety guard, audit trail logging, and OWASP Top 10 regression suite.

### Phase 6 — Core Functionality (PR #51–#60)
- Case stage state machine, uploaded case evidence context injection, TF-IDF RAG retrieval, curated legal KB seeder, compliance/document PDF report tables, persistent `AssistantThread` history, dedicated `/api/research/search`, `CaseDeadline` tracker, lawyer review queue, and E2E consultation lifecycle test.

### Phase 7 — Advanced Functionality (PR #61–#70)
- Domain intake templates, document diff engine, DOCX/PDF/TXT draft exports, multi-language agent directives & i18n disclaimers, Legal Aid resource matcher, statute of limitations calculator, batch upload & ZIP evidence binder export, `UserPreference` settings, dashboard insights, and Phase 7 integration suite.

### Phase 8 — AI & Intelligent Features (PR #71–#80)
- Pluggable `AIProvider` (`watsonx`/`mock`/`fallback`), LLM JSON syntax auto-repair, chunked hybrid BM25 + TF-IDF retriever, legal citation verifier & hallucination guard, reversible PII redaction engine, legal issue triage & urgency scorer, persistent `Case.agent_trace` explainability, SSE streaming chat endpoints, contract playbook benchmarking, and Phase 8 AI evaluation benchmarks.

### Phase 9 — Testing & Performance (PR #81–#90)
- Multi-agent unit & error-path suite, Auth/RBAC authorization matrix, real PDF (`pypdf`/`PyPDF2`)/DOCX/PNG parser tests, thread-safe `TTLCache` with KB invalidation, O(1) batch SQL query optimization, `ThreadPoolExecutor` async job queue, HTTP gzip compression & ETag `304`, concurrency/latency benchmarks, live threaded WSGI HTTP smoke tests, and CI `>=85%` coverage gate enforcement.

### Phase 10 — DevOps & Production Readiness (PR #91–#100)
- Production WSGI (`wsgi.py`, `gunicorn.conf.py`), multi-stage non-root `Dockerfile`, `docker-compose.yml` + Nginx SSE reverse proxy, Kubernetes `/api/health/live` & `/api/health/ready` probes, Prometheus `/api/metrics`, `manage.py` operations CLI, Bandit SAST & `pip-audit` CI workflow, strict runtime config validation & launch scripts, full documentation suite, and v1.0.0 release readiness.
