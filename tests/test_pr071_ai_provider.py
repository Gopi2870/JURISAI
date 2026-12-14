"""Tests for PR #71: AI provider abstraction and deterministic offline fallback."""

import json
from unittest.mock import patch

import config
import watsonx_client
from services.ai_provider import FallbackAIProvider, OfflineMockProvider, WatsonXProvider, get_ai_provider
from watsonx_client import WatsonXError


def test_offline_mock_provider_responses():
    prov = get_ai_provider(mode="mock")
    assert isinstance(prov, OfflineMockProvider)

    comp = json.loads(prov.chat([{"role": "user", "content": "Check notice"}], system_prompt="compliance_status JSON"))
    assert comp["compliance_status"] == "needs_review"

    research = prov.chat([{"role": "user", "content": "overtime pay"}], system_prompt="legal statutes research")
    assert "Applicable Law & Statutes" in research


def test_fallback_provider_recovers_from_watsonx_error(monkeypatch):
    fallback_prov = get_ai_provider(mode="watsonx", allow_fallback=True)
    assert isinstance(fallback_prov, FallbackAIProvider)

    with patch("watsonx_client.chat", side_effect=WatsonXError("network timeout")):
        reply = fallback_prov.chat([{"role": "user", "content": "What should I do?"}], system_prompt="advice")
    assert "Offline Mode" in reply

    # Also verify watsonx_client.chat dispatches cleanly when AI_PROVIDER='mock'
    monkeypatch.setattr(config, "AI_PROVIDER", "mock")
    res = watsonx_client.chat([{"role": "user", "content": "Draft demand letter"}], system_prompt="draft legal")
    assert "FORMAL NOTICE" in res
    assert isinstance(get_ai_provider(mode="watsonx", allow_fallback=False), WatsonXProvider)
