"""Tests for PR #29: ARIA attributes, focus-visible styles, and Escape keyboard support."""

from pathlib import Path


def test_accessibility_attributes_and_escape_handling():
    html = Path("templates/index.html").read_text(encoding="utf-8")
    assert 'aria-label="Main Navigation"' in html
    assert 'aria-label="Toggle dark mode"' in html
    assert 'aria-label="Toggle notifications"' in html
    assert 'aria-live="polite"' in html

    css = Path("static/css/app.css").read_text(encoding="utf-8")
    assert ":focus-visible" in css
    assert "#menu-toggle{display:flex}" in css

    app_js = Path("static/js/app.js").read_text(encoding="utf-8")
    assert "ev.key === 'Escape'" in app_js
