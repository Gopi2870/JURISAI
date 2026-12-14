"""Tests for PR #25: assistant markdown chat rendering and quick-reply chips."""

from pathlib import Path


def test_chat_markdown_rendering_and_quick_replies():
    ui_js = Path("static/js/ui.js").read_text(encoding="utf-8")
    assert "mdToHtml(_cleanAssistantDisplay(text))" in ui_js

    cases_js = Path("static/js/cases.js").read_text(encoding="utf-8")
    assert "function updateQuickReplies" in cases_js
    assert "async function sendQuickReply" in cases_js

    html = Path("templates/index.html").read_text(encoding="utf-8")
    assert 'id="chat-quick-replies"' in html
    assert "sendQuickReply('Demand Letter')" in html
