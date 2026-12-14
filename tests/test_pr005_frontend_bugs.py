"""Tests for PR #5: frontend openCase restoration, XSS escaping, and HTML integrity."""

import re


from pathlib import Path


def _read_html() -> str:
    parts = [Path("templates/index.html").read_text(encoding="utf-8")]
    for js_file in sorted(Path("static/js").glob("*.js")):
        parts.append(js_file.read_text(encoding="utf-8"))
    return "\n".join(parts)


def test_no_duplicate_style_attribute_on_admin_kb():
    html = _read_html()
    match = re.search(r'<div\s+id="admin-kb"[^>]*>', html)
    assert match is not None
    tag = match.group(0)
    assert len(re.findall(r'\bstyle\s*=', tag)) == 1


def test_open_case_preserves_case_id_and_fetches_history():
    html = _read_html()
    assert "navigate('consultation', { preserveCase: true })" in html
    assert "apiFetch(`/cases/${id}`)" in html
    assert "c.chat_history" in html


def test_xss_escaping_applied_to_state_country_and_jurisdiction():
    html = _read_html()
    assert "${esc(c.country||'')}${c.state?', '+esc(c.state):''}" in html
    assert "${esc(d.jurisdiction||'all')}" in html


def test_clear_err_helper_present_and_used():
    html = _read_html()
    assert "function clearErr(" in html
    assert "clearErr('li-err')" in html
    assert "clearErr('su-err')" in html
