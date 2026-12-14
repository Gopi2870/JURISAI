"""Tests for PR #99: Production Documentation Suite & Path Integrity."""

from pathlib import Path
import re


def test_documentation_suite_and_referenced_paths_exist():
    root = Path(__file__).resolve().parent.parent
    docs = ("README.md", "ARCHITECTURE.md", "DEPLOYMENT.md", "SECURITY.md", "CONTRIBUTING.md")

    for name in docs:
        path = root / name
        assert path.is_file(), f"Missing documentation file {name}"
        content = path.read_text(encoding="utf-8")
        assert len(content.strip()) >= 400

    # Verify markdown links in README resolve to existing files
    readme = (root / "README.md").read_text(encoding="utf-8")
    for target in re.findall(r"\[[^\]]+\]\(([^)#]+\.md)\)", readme):
        assert (root / target).is_file(), f"Broken doc link in README.md: {target}"

    # Verify key referenced implementation files exist on disk
    referenced_files = (
        "app.py",
        "config.py",
        "models.py",
        "orchestrator.py",
        "watsonx_client.py",
        "wsgi.py",
        "gunicorn.conf.py",
        "manage.py",
        "Dockerfile",
        "docker-compose.yml",
        "deploy/nginx.conf",
        ".github/workflows/ci.yml",
        ".github/workflows/security.yml",
    )
    for rel in referenced_files:
        assert (root / rel).is_file(), f"Documented file missing: {rel}"
