"""Tests for PR #97: Security Audit Workflow, Pre-Commit, and Secret Hygiene."""

from pathlib import Path
import re
import tomllib


def test_security_workflow_precommit_and_no_secret_leaks():
    root = Path(__file__).resolve().parent.parent

    sec_wf = (root / ".github" / "workflows" / "security.yml").read_text(encoding="utf-8")
    assert "bandit -c pyproject.toml" in sec_wf
    assert "pip-audit -r requirements.txt" in sec_wf

    precommit = (root / ".pre-commit-config.yaml").read_text(encoding="utf-8")
    assert "detect-private-key" in precommit
    assert "flake8" in precommit
    assert "bandit" in precommit

    pyproject = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    assert "tests" in pyproject["tool"]["bandit"]["exclude_dirs"]

    # Ensure no private keys or live secret tokens were accidentally committed in Python sources
    private_key_re = re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")
    for py_file in root.rglob("*.py"):
        if ".venv" in py_file.parts or "venv" in py_file.parts or "tests" in py_file.parts:
            continue
        content = py_file.read_text(encoding="utf-8", errors="ignore")
        assert not private_key_re.search(content), f"Private key material found in {py_file}"
