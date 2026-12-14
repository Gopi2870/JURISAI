# Contributing to JURISAI

## Development Setup

```bash
python -m venv .venv
# Activate venv, then:
pip install -r requirements.txt
pip install pytest pytest-cov flake8 bandit
```

## Quality & Testing Checks

Every pull request must pass CI checks defined in `.github/workflows/ci.yml` and `.github/workflows/security.yml`:

1. **Linting:** `flake8 .` (`max-line-length = 120` configured in `.flake8`).
2. **Frontend JS Check:** `node --check static/js/*.js` and `node --test tests/frontend/ui_helpers.test.mjs`.
3. **App Compilation:** `python -m compileall -q .` and `python -c "import app; assert app.create_app() is not None"`.
4. **Tests & Coverage Gate:** `pytest -v --tb=short --cov=. --cov-report=term-missing --cov-fail-under=85`.
5. **Security Audit:** `bandit -c pyproject.toml -r . -ll -q`.

## Pull Request Workflow

1. Create a focused feature/fix branch from `main`.
2. Add or update automated tests under `tests/`.
3. Run `flake8 .` and `pytest` locally before pushing.
4. Keep Alembic migrations (`migrations/versions/`) synchronized with `models.py` schema changes.
