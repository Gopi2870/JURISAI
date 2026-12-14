"""
Extended Orchestrator — coordinates all agents with consultation-form
pre-intake, RAG research, compliance checks, and report generation.

Workflow stages:
  consultation_form → intake → research → advice → document_choice → complete
"""

import logging
import time
from datetime import datetime, timezone
from agents import advice_agent, document_agent
from agents import rag_agent, compliance_agent
from agents.utils import extract_json_block

logger = logging.getLogger(__name__)


class LegalAidOrchestrator:
    """
    Full multi-agent orchestrator with extended consultation flow.

    Pre-intake data (set before first chat message):
        case_type    : legal domain
        country      : country string
        state        : state/province
        language     : user language
        urgency      : high|medium|low
        description  : initial description from consultation form
    """

    def __init__(self):
        self.stage: str = "intake"
        self.history: list[dict] = []
        self.intake: dict | None = None
        self.research: str = ""
        self.advice: str = ""
        self.document: str = ""
        self.compliance: dict | None = None
        # Pre-intake context from consultation form
        self.case_type: str = ""
        self.country: str = ""
        self.state: str = ""
        self.language: str = "English"
        self.urgency: str = "medium"
        self.description: str = ""
        self.document_context: str = ""
        self.trace: list[dict] = []
        # Flask app ref for RAG DB access
        self._app = None

    def set_app(self, app):
        self._app = app

    def _record_trace(
        self,
        agent: str,
        stage: str,
        summary: str,
        confidence: float = 0.85,
        duration_ms: int = 0,
        meta: dict | None = None,
    ):
        self.trace.append({
            "step": len(self.trace) + 1,
            "agent": agent,
            "stage": stage,
            "summary": summary,
            "confidence": round(max(0.0, min(1.0, float(confidence))), 2),
            "duration_ms": max(0, int(duration_ms)),
            "meta": meta or {},
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })

    def set_consultation_context(self, case_type: str, country: str, state: str,
                                  language: str, urgency: str, description: str):
        """Called once before the first chat message with the form data."""
        self.case_type   = case_type
        self.country     = country
        self.state       = state
        self.language    = language
        self.urgency     = urgency
        self.description = description

    # ── Public API ─────────────────────────────────────────────────────────────

    def send(self, user_message: str) -> dict:
        if self.stage == "intake":
            return self._handle_intake(user_message)
        if self.stage == "document_choice":
            return self._handle_document_choice(user_message)
        return {
            "stage": self.stage,
            "reply": "Processing… please wait.",
            "complete": False,
            "outputs": None,
        }

    def run_analysis(self) -> dict:
        if not self.intake:
            raise RuntimeError("Intake must be complete before running analysis.")

        summary      = self.intake["summary"]
        domain       = self.intake.get("domain", self.case_type or "other")
        jurisdiction = f"{self.country}, {self.state}".strip(", ") or self.intake.get("jurisdiction", "unspecified")
        enriched_summary = summary
        if self.document_context:
            enriched_summary = f"{summary}\n\n[Attached Case Evidence]\n{self.document_context}"

        lang_kwargs = {"language": self.language} if self.language and self.language != "English" else {}

        # Stage: Research (RAG-enhanced)
        self.stage    = "research"
        t0 = time.perf_counter()
        self.research = rag_agent.run(enriched_summary, jurisdiction, domain, self._app, **lang_kwargs)
        self._record_trace(
            agent="rag_agent",
            stage="research",
            summary=f"Retrieved statutes and precedents for {domain} ({jurisdiction})",
            confidence=0.88 if self.research else 0.4,
            duration_ms=int((time.perf_counter() - t0) * 1000),
            meta={"domain": domain, "jurisdiction": jurisdiction, "output_chars": len(self.research or "")},
        )

        # Stage: Advice
        self.stage = "advice"
        t0 = time.perf_counter()
        self.advice = advice_agent.run(enriched_summary, self.research, domain, jurisdiction, **lang_kwargs)
        self._record_trace(
            agent="advice_agent",
            stage="advice",
            summary=f"Synthesized structured legal advice ({self.language})",
            confidence=0.86 if self.advice else 0.4,
            duration_ms=int((time.perf_counter() - t0) * 1000),
            meta={"language": self.language, "output_chars": len(self.advice or "")},
        )

        # Stage: Compliance check (auto, non-blocking)
        t0 = time.perf_counter()
        try:
            self.compliance = compliance_agent.run(
                summary, jurisdiction, domain, document_text=self.document_context
            )
            risk = (self.compliance or {}).get("risk_level", "unknown") if isinstance(self.compliance, dict) else "unknown"
            self._record_trace(
                agent="compliance_agent",
                stage="compliance",
                summary=f"Evaluated compliance posture (risk_level={risk})",
                confidence=0.84 if self.compliance else 0.5,
                duration_ms=int((time.perf_counter() - t0) * 1000),
                meta={"risk_level": risk},
            )
        except Exception as exc:
            logger.exception("Compliance check failed during consultation analysis: %s", exc)
            self.compliance = None
            self._record_trace(
                agent="compliance_agent",
                stage="compliance",
                summary="Compliance sub-agent skipped due to non-blocking failure",
                confidence=0.0,
                duration_ms=int((time.perf_counter() - t0) * 1000),
                meta={"error": str(exc)[:120]},
            )

        # Stage: Ask about document drafting
        self.stage = "document_choice"
        return {
            "stage": "document_choice",
            "reply": (
                "✅ I've completed the legal research and prepared your advice. "
                "Would you also like me to draft a legal document for your situation? "
                "(e.g. demand letter, cease & desist, complaint form)\n\n"
                "Reply with **yes** (or specify the document type), or **no** to skip."
            ),
            "complete": False,
            "outputs": None,
        }

    # ── Internal helpers ────────────────────────────────────────────────────────

    def _build_intake_system_prompt(self) -> str:
        """Build a context-aware intake system prompt using pre-filled form data."""
        from agents.intake_agent import SYSTEM_PROMPT as BASE

        context_lines = []
        if self.case_type:
            context_lines.append(f"Case type: {self.case_type}")
        if self.country:
            context_lines.append(f"Country: {self.country}")
        if self.state:
            context_lines.append(f"State/Province: {self.state}")
        if self.language and self.language != "English":
            context_lines.append(f"User's preferred language: {self.language}")
        if self.urgency:
            context_lines.append(f"Urgency: {self.urgency}")
        if self.description:
            context_lines.append(f"Initial description: {self.description}")
        if self.document_context:
            context_lines.append(f"Attached case documents:\n{self.document_context}")

        if not context_lines:
            return BASE

        context_block = "\n".join(context_lines)
        return (
            BASE
            + f"\n\nPRE-FILLED CONTEXT (already collected via form — do NOT ask again):\n{context_block}\n"
            + "Focus your questions on specifics not covered by the pre-filled context."
        )

    def _handle_intake(self, user_message: str) -> dict:
        # Build history with context-aware system prompt embedded as first user turn
        system_prompt = self._build_intake_system_prompt()

        full_history = self.history + [{"role": "user", "content": user_message}]
        import watsonx_client
        t0 = time.perf_counter()
        reply = watsonx_client.chat(full_history, system_prompt=system_prompt)
        intake_ms = int((time.perf_counter() - t0) * 1000)

        self.history.append({"role": "user",      "content": user_message})
        self.history.append({"role": "assistant",  "content": reply})

        # Check for completed intake JSON
        intake_data = extract_json_block(reply)
        if intake_data is None and "```" in reply:
            logger.warning("Failed to parse fenced intake JSON from model reply")

        if intake_data:
            # Merge form context into intake
            if not intake_data.get("jurisdiction"):
                intake_data["jurisdiction"] = f"{self.country}, {self.state}".strip(", ")
            if not intake_data.get("domain") and self.case_type:
                intake_data["domain"] = self.case_type
            if not intake_data.get("urgency") and self.urgency:
                intake_data["urgency"] = self.urgency

            self.intake = intake_data
            self.stage  = "post_intake"
            self._record_trace(
                agent="intake_agent",
                stage="post_intake",
                summary=f"Completed intake extraction for {intake_data.get('domain', 'other')}",
                confidence=0.92,
                duration_ms=intake_ms,
                meta={"domain": intake_data.get("domain"), "urgency": intake_data.get("urgency")},
            )
            return {
                "stage":    "post_intake",
                "reply":    reply,
                "complete": False,
                "outputs":  None,
                "trigger_analysis": True,
            }

        self._record_trace(
            agent="intake_agent",
            stage="intake",
            summary="Collected follow-up intake turn",
            confidence=0.78,
            duration_ms=intake_ms,
        )
        return {
            "stage":    "intake",
            "reply":    reply,
            "complete": False,
            "outputs":  None,
        }

    def _handle_document_choice(self, user_message: str) -> dict:
        lower = user_message.strip().lower()
        if lower in ("no", "nope", "skip", "no thanks", "no thank you", "n"):
            self.stage = "complete"
            self._record_trace(
                agent="document_agent",
                stage="complete",
                summary="User skipped optional legal document drafting",
                confidence=1.0,
            )
            return self._build_complete_response(document_drafted=False)

        doc_type = "auto"
        skip_words = {"yes", "sure", "ok", "okay", "please", "draft", "y", "yep", "yeah"}
        if lower not in skip_words and len(lower) > 3:
            doc_type = user_message.strip()

        intake_ctx = self.intake or {}
        intake_summary = intake_ctx.get("summary", self.description)
        domain         = intake_ctx.get("domain", self.case_type or "other")
        jurisdiction   = intake_ctx.get(
            "jurisdiction",
            f"{self.country}, {self.state}".strip(", ") or "unspecified"
        )

        doc_kwargs = {"language": self.language} if self.language and self.language != "English" else {}
        t0 = time.perf_counter()
        self.document = document_agent.run(
            intake_summary=intake_summary,
            domain=domain,
            jurisdiction=jurisdiction,
            document_type=doc_type,
            **doc_kwargs,
        )
        self._record_trace(
            agent="document_agent",
            stage="complete",
            summary=f"Drafted legal document ({doc_type})",
            confidence=0.87 if self.document else 0.4,
            duration_ms=int((time.perf_counter() - t0) * 1000),
            meta={"document_type": doc_type, "output_chars": len(self.document or "")},
        )
        self.stage = "complete"
        return self._build_complete_response(document_drafted=True)

    def _build_complete_response(self, document_drafted: bool) -> dict:
        return {
            "stage":    "complete",
            "reply":    "Your legal aid package is ready. View the full report in the Reports tab.",
            "complete": True,
            "outputs": {
                "intake":     self.intake,
                "research":   self.research,
                "advice":     self.advice,
                "document":   self.document if document_drafted else None,
                "compliance": self.compliance,
                "trace":      self.trace,
            },
        }

    def to_dict(self) -> dict:
        """Serialise orchestrator state for persistence."""
        return {
            "stage":       self.stage,
            "history":     self.history,
            "intake":      self.intake,
            "research":    self.research,
            "advice":      self.advice,
            "document":    self.document,
            "compliance":  self.compliance,
            "case_type":   self.case_type,
            "country":     self.country,
            "state":       self.state,
            "language":    self.language,
            "urgency":     self.urgency,
            "description": self.description,
            "document_context": self.document_context,
            "trace":       self.trace,
        }

    @classmethod
    def from_dict(cls, data: dict, app=None) -> "LegalAidOrchestrator":
        """Reconstruct orchestrator state from serialised data."""
        orch = cls()
        if app is not None:
            orch.set_app(app)
        orch.set_consultation_context(
            case_type=data.get("case_type", ""),
            country=data.get("country", ""),
            state=data.get("state", ""),
            language=data.get("language", "English"),
            urgency=data.get("urgency", "medium"),
            description=data.get("description", ""),
        )
        orch.stage = data.get("stage") or "intake"
        orch.history = list(data.get("history") or [])
        orch.intake = data.get("intake")
        orch.research = data.get("research") or ""
        orch.advice = data.get("advice") or ""
        orch.document = data.get("document") or ""
        orch.compliance = data.get("compliance")
        orch.document_context = data.get("document_context") or ""
        orch.trace = list(data.get("trace") or [])
        return orch
