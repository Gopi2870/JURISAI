"""Pluggable AI model provider abstraction with deterministic offline fallback."""

import json
import logging
from abc import ABC, abstractmethod

import config

logger = logging.getLogger(__name__)


class AIProvider(ABC):
    """Abstract interface for LLM chat completion providers."""

    name: str = "base"

    @abstractmethod
    def chat(
        self,
        messages: list[dict],
        system_prompt: str = "",
        max_tokens: int = 1500,
        temperature: float = 0.3,
    ) -> str:
        """Generate an assistant completion for the supplied conversation messages."""


class OfflineMockProvider(AIProvider):
    """Deterministic offline provider for local development, demos, and degraded fallback."""

    name = "offline_mock"

    def chat(
        self,
        messages: list[dict],
        system_prompt: str = "",
        max_tokens: int = 1500,
        temperature: float = 0.3,
    ) -> str:
        sys_l = (system_prompt or "").lower()
        last_user = ""
        for msg in reversed(messages or []):
            if msg.get("role") == "user":
                last_user = str(msg.get("content") or "")
                break
        user_l = last_user.lower()

        if "compliance" in sys_l or "compliance_status" in sys_l:
            return json.dumps({
                "compliance_status": "needs_review",
                "compliance_score": 68,
                "applicable_laws": ["General Statutory Fairness Standard"],
                "issues": [{"severity": "medium", "detail": "Verify written notice timeline and statutory caps."}],
                "recommendations": ["Send written demand notice and retain dated receipts."],
                "summary": "Baseline offline compliance evaluation completed.",
            })

        if "contract" in sys_l and "risk" in sys_l:
            return json.dumps({
                "risk_score": "medium",
                "risk_score_numeric": 52,
                "summary": "Offline contract review identified notice and indemnity clauses for verification.",
                "clauses": [{"title": "Termination & Notice", "risk": "medium"}],
                "flags": ["Verify unilateral termination notice period."],
            })

        if "intake" in sys_l and ("json" in sys_l or "summary" in sys_l):
            payload = {
                "summary": last_user[:300] or "Client legal consultation facts collected.",
                "domain": "other",
                "jurisdiction": "General",
                "urgency": "medium",
            }
            return f"Thank you for sharing these details.\n```json\n{json.dumps(payload)}\n```"

        if "research" in sys_l or "statutes" in sys_l:
            return (
                "## Applicable Law & Statutes\n"
                "- [General Statutory Remedy Principle] Written notice and limitation compliance apply.\n"
                "## Key Cases & Precedents\n"
                "- [Standard Procedural Fairness Benchmark (Offline Mode)]\n"
                "## Legal Standards Applied\n"
                "Documented written evidence governs civil and administrative claims.\n"
                "DISCLAIMER: General legal information, not legal advice."
            )

        if "draft" in sys_l or "demand" in user_l:
            return (
                "# FORMAL NOTICE / DEMAND LETTER\n\n"
                "Date: [DATE]\nTo: [COUNTERPARTY NAME]\n\n"
                f"Re: {last_user[:120] or 'Legal Notice'}\n\n"
                "Please take notice to resolve this matter within 14 days.\n\n"
                "NOTES FOR USER:\nFill in bracketed placeholders before sending."
            )

        return (
            "## Legal Guidance (Offline Mode)\n"
            "Preserve all contracts, dated messages, and payment records, verify applicable "
            "filing deadlines, and send a clear written summary to the other party.\n\n"
            "DISCLAIMER: General legal information, not legal advice."
        )


class WatsonXProvider(AIProvider):
    """IBM WatsonX production LLM provider."""

    name = "watsonx"

    def chat(
        self,
        messages: list[dict],
        system_prompt: str = "",
        max_tokens: int = 1500,
        temperature: float = 0.3,
    ) -> str:
        import watsonx_client

        return watsonx_client.chat(
            messages=messages,
            system_prompt=system_prompt,
            max_tokens=max_tokens,
            temperature=temperature,
            _bypass_provider_dispatch=True,
        )


class FallbackAIProvider(AIProvider):
    """Wraps a primary AIProvider and falls back gracefully on upstream errors."""

    def __init__(self, primary: AIProvider, fallback: AIProvider):
        self.primary = primary
        self.fallback = fallback
        self.name = f"{primary.name}+fallback"

    def chat(
        self,
        messages: list[dict],
        system_prompt: str = "",
        max_tokens: int = 1500,
        temperature: float = 0.3,
    ) -> str:
        try:
            return self.primary.chat(
                messages=messages,
                system_prompt=system_prompt,
                max_tokens=max_tokens,
                temperature=temperature,
            )
        except Exception as exc:
            logger.warning("Primary AI provider %s failed (%s); using %s", self.primary.name, exc, self.fallback.name)
            return self.fallback.chat(
                messages=messages,
                system_prompt=system_prompt,
                max_tokens=max_tokens,
                temperature=temperature,
            )


def get_ai_provider(mode: str | None = None, allow_fallback: bool | None = None) -> AIProvider:
    """Resolve the active AIProvider from explicit args or configuration."""
    selected = (mode or getattr(config, "AI_PROVIDER", "watsonx")).strip().lower()
    if selected in ("mock", "offline"):
        return OfflineMockProvider()
    primary = WatsonXProvider()
    fallback_enabled = (
        allow_fallback
        if allow_fallback is not None
        else bool(getattr(config, "AI_FALLBACK_ON_ERROR", False))
    )
    if fallback_enabled:
        return FallbackAIProvider(primary, OfflineMockProvider())
    return primary
