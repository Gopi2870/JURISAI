"""Tests for PR #30: execute frontend JS unit tests and syntax checks."""

import shutil
import subprocess
from pathlib import Path


def test_frontend_js_syntax_and_node_tests():
    node_bin = shutil.which("node")
    assert node_bin is not None, "Node.js is required for frontend verification"

    for js_file in sorted(Path("static/js").glob("*.js")):
        res = subprocess.run([node_bin, "--check", str(js_file)], capture_output=True, text=True)
        assert res.returncode == 0, f"Syntax error in {js_file}: {res.stderr}"

    test_res = subprocess.run(
        [node_bin, "--test", "tests/frontend/ui_helpers.test.mjs"],
        capture_output=True,
        text=True,
    )
    assert test_res.returncode == 0, f"Frontend unit tests failed:\n{test_res.stdout}\n{test_res.stderr}"
