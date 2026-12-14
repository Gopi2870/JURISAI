"""Tests for PR #90: Coverage Gate Configuration Verification."""

from pathlib import Path
import tomllib


def test_pyproject_and_ci_enforce_coverage_gate():
    root = Path(__file__).resolve().parent.parent
    pyproject = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    omits = pyproject["tool"]["coverage"]["run"]["omit"]
    assert "tests/*" in omits
    assert "migrations/*" in omits

    ci_text = (root / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "--cov=." in ci_text
    assert "--cov-fail-under=85" in ci_text
