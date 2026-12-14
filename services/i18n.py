"""Multi-language normalization, prompt directives, and localized legal disclaimers."""

SUPPORTED_LANGUAGES: tuple[str, ...] = (
    "English",
    "Spanish",
    "French",
    "German",
    "Hindi",
    "Arabic",
    "Portuguese",
)

_LANG_MAP = {lang.lower(): lang for lang in SUPPORTED_LANGUAGES}

LOCALIZED_DISCLAIMERS: dict[str, str] = {
    "English": "DISCLAIMER: This information is for general legal education only and does not constitute formal legal advice.",
    "Spanish": "AVISO LEGAL: Esta informacion es solo orientacion general y no sustituye el asesoramiento de un abogado.",
    "French": "AVERTISSEMENT : Ces informations sont fournies a titre indicatif uniquement et ne constituent pas un avis juridique.",
    "German": "HINWEIS: Diese Informationen dienen nur der allgemeinen Orientierung und ersetzen keine anwaltliche Rechtsberatung.",
    "Hindi": "अस्वीकरण: यह जानकारी केवल सामान्य कानूनी मार्गदर्शन के लिए है और औपचारिक कानूनी सलाह नहीं है।",
    "Arabic": "إخلاء مسؤولية: هذه المعلومات للإرشاد القانوني العام فقط ولا تُعد استشارة قانونية رسمية.",
    "Portuguese": "AVISO LEGAL: Estas informacoes destinam-se apenas a orientacao geral e nao constituem aconselhamento juridico.",
}


def normalize_language(language: str | None) -> str:
    """Normalize *language* against SUPPORTED_LANGUAGES, defaulting to ``English``."""
    raw = (language or "English").strip().lower()
    return _LANG_MAP.get(raw, "English")


def language_prompt_directive(language: str | None) -> str:
    """Return a system/prompt directive instructing the model to reply in *language*."""
    norm = normalize_language(language)
    if norm == "English":
        return ""
    return f"\n\nLANGUAGE REQUIREMENT: Write the full response in {norm}, keeping citations clear."


def get_localized_disclaimer(language: str | None) -> str:
    """Return the localized legal aid disclaimer for *language*."""
    norm = normalize_language(language)
    return LOCALIZED_DISCLAIMERS.get(norm, LOCALIZED_DISCLAIMERS["English"])
