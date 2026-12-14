"""Tests for PR #64: Multi-language prompt localization and disclaimers."""

from unittest.mock import patch

from orchestrator import LegalAidOrchestrator
from services.i18n import SUPPORTED_LANGUAGES, get_localized_disclaimer, language_prompt_directive, normalize_language


def test_i18n_helpers_and_languages_endpoint(client):
    assert normalize_language("spanish") == "Spanish"
    assert normalize_language("Klingon") == "English"
    assert language_prompt_directive("English") == ""
    assert "Spanish" in language_prompt_directive("Spanish")
    assert "AVISO LEGAL" in get_localized_disclaimer("Spanish")

    resp = client.get("/api/templates/languages")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["languages"] == list(SUPPORTED_LANGUAGES)
    assert "Hindi" in data["disclaimers"]


def test_orchestrator_propagates_non_english_language_to_agents():
    orch = LegalAidOrchestrator()
    orch.set_consultation_context("housing", "Spain", "Madrid", "Spanish", "medium", "Rent deposit dispute")
    orch.intake = {"summary": "Deposit withheld", "domain": "housing", "jurisdiction": "Spain, Madrid"}

    captured = []

    def _fake_chat(messages, **_kwargs):
        captured.append(messages[0]["content"])
        return "Respuesta legal"

    with (
        patch("watsonx_client.chat", side_effect=_fake_chat),
        patch("agents.compliance_agent.run", return_value={"compliance_status": "checked"}),
    ):
        orch.run_analysis()
        orch._handle_document_choice("demand letter")

    assert len(captured) == 3
    for prompt_text in captured:
        assert "LANGUAGE REQUIREMENT: Write the full response in Spanish" in prompt_text
