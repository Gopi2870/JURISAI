# JURISAI Security Policy & Controls

## Implemented Security Controls

1. **Authentication & Token Lifecycle (`auth.py`, `routes/auth.py`):**
   - `bcrypt` password hashing.
   - JWT validation enforcing `iss="jurisai"`, `aud="jurisai-api"`, token `type` (`access` vs `refresh`), and `jti` revocation via `RevokedToken`.
   - Refresh token rotation (`POST /api/auth/refresh`) and dual-token logout revocation (`POST /api/auth/logout`).
   - Account lockout after consecutive failed logins (`423 ACCOUNT_LOCKED`) and bounded OTP verification attempts.
2. **Authorization & Isolation:**
   - Role-based access control (`@role_required("admin")`, `@role_required("lawyer", "admin")`) blocking self-registration as `admin`.
   - User ownership checks across cases, notes, deadlines, documents, reports, assistant threads, and background jobs.
3. **Input, Upload & Prompt Protection:**
   - Prompt-injection & `<script>` guard (`services/safety_guard.py`) plus reversible PII detection/redaction (`services/pii_redactor.py`).
   - Upload filename sanitization, extension allow-listing, size enforcement, and magic-byte/executable validation (`services/storage_service.py`).
4. **Transport, Rate Limiting & Auditing:**
   - Sliding-window rate limiting (`services/rate_limiter.py`) returning `429` with `Retry-After` and `X-RateLimit-*` headers.
   - Security headers middleware (`services/security_headers.py`) applying CSP, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, and configurable HSTS.
   - Persistent `AuditLog` tracking security and admin events (`services/audit_service.py`).
5. **Automated Scanning:**
   - `.github/workflows/security.yml` executes Bandit SAST (`pyproject.toml` config) and `pip-audit` dependency checks.

## Reporting Vulnerabilities

Please report suspected security issues privately to the repository maintainers rather than opening public issues with exploit details.
