"""Tests for PR #81: Multi-Agent Unit, Branch, and Error-Path Coverage."""

from agents import advice_agent, compliance_agent, contract_review_agent, document_agent, legal_assistant_agent, rag_agent


def test_advice_and_document_agents_language_and_prompts(monkeypatch):
    calls = []

    def fake_chat(messages, system_prompt="", max_tokens=1500, temperature=0.3):
        calls.append({"messages": messages, "system_prompt": system_prompt, "max_tokens": max_tokens})
        return "Mocked localized response."

    monkeypatch.setattr("watsonx_client.chat", fake_chat)

    advice = advice_agent.run(
        "Unpaid wages dispute",
        "Payment of Wages Act s.5 applies.",
        "employment",
        "India",
        language="Spanish",
    )
    assert advice == "Mocked localized response."
    assert "Spanish" in calls[-1]["messages"][0]["content"]

    draft = document_agent.run(
        "Unpaid wages dispute",
        "employment",
        "India",
        document_type="Demand Letter",
        language="Hindi",
    )
    assert draft == "Mocked localized response."
    assert "Demand Letter" in calls[-1]["messages"][0]["content"]
    assert "Hindi" in calls[-1]["messages"][0]["content"]


def test_compliance_and_contract_agents_repair_and_error_fallbacks(monkeypatch):
    seq = iter(["not valid json at all", '{"overall_status": "compliant", "compliance_score": 92}'])
    monkeypatch.setattr("watsonx_client.chat", lambda *_a, **_kw: next(seq))

    comp_ok = compliance_agent.run(
        "GDPR check",
        "EU",
        "business",
        document_text="X" * 3500,
    )
    assert comp_ok["overall_status"] == "compliant"
    assert comp_ok["compliance_score"] == 92
    assert "disclaimer" in comp_ok

    def explode(*_a, **_kw):
        raise RuntimeError("Upstream timeout")

    monkeypatch.setattr("watsonx_client.chat", explode)
    comp_err = compliance_agent.run("GDPR check", "EU", "business")
    assert comp_err["overall_status"] == "unknown"
    assert comp_err["compliance_score"] == 0

    seq2 = iter(["broken", '{"overall_assessment": "fair", "fairness_score": 88}'])
    monkeypatch.setattr("watsonx_client.chat", lambda *_a, **_kw: next(seq2))
    rev_ok = contract_review_agent.run("Clause " * 2000, party_role="tenant", jurisdiction="UK")
    assert rev_ok["overall_assessment"] == "fair"
    assert rev_ok["fairness_score"] == 88

    monkeypatch.setattr("watsonx_client.chat", explode)
    rev_err = contract_review_agent.run("Short contract")
    assert rev_err["overall_assessment"] == "unknown"
    assert rev_err["fairness_score"] == 50


def test_assistant_context_injection_and_rag_agent_branches(monkeypatch):
    seen_messages = []

    def fake_assistant_chat(messages, system_prompt="", **_kw):
        seen_messages.append(messages)
        return "Plain-language answer."

    monkeypatch.setattr("watsonx_client.chat", fake_assistant_chat)

    original = [{"role": "user", "content": "What is notice pay?"}]
    reply = legal_assistant_agent.chat(
        original,
        context={"domain": "employment", "jurisdiction": "India", "case_summary": "Terminated without notice"},
    )
    assert reply == "Plain-language answer."
    # Input list is not mutated in place
    assert original[0]["content"] == "What is notice pay?"
    assert "Legal domain: employment" in seen_messages[0][0]["content"]

    monkeypatch.setattr(
        "agents.rag_agent._retrieve_knowledge",
        lambda *_a, **_kw: [{"title": "Tenancy Act s.11", "content": "Deposit limit", "source": "KB", "score": 0.9}],
    )
    monkeypatch.setattr("watsonx_client.chat", lambda msgs, **_kw: f"RESEARCH:{len(msgs[0]['content'])}")
    brief = rag_agent.run("Deposit dispute", "India", "housing", app=None, language="French")
    assert brief.startswith("RESEARCH:")
