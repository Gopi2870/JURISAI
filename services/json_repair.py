"""Structured LLM JSON extraction, local syntax repair, and retry-based repair."""

import ast
import json
import re
from typing import Callable

from agents.utils import extract_json_block

_TRAILING_COMMA_RE = re.compile(r",\s*([}\]])")


def repair_json_syntax(raw_text: str) -> dict | None:
    """Attempt local syntactic repair on near-JSON model output (trailing commas / single quotes)."""
    parsed = extract_json_block(raw_text)
    if parsed is not None:
        return parsed

    cleaned = (raw_text or "").strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end <= start:
        return None
    snippet = _TRAILING_COMMA_RE.sub(r"\1", cleaned[start:end + 1])

    try:
        obj = json.loads(snippet)
        return obj if isinstance(obj, dict) else None
    except ValueError:
        pass

    try:
        py_obj = ast.literal_eval(snippet)
        if isinstance(py_obj, dict):
            return json.loads(json.dumps(py_obj))
    except (ValueError, SyntaxError, TypeError):
        return None
    return None


def parse_structured_json(
    raw_text: str,
    required_keys: tuple[str, ...] = (),
    defaults: dict | None = None,
    repair_fn: Callable[[str, list[str]], str] | None = None,
) -> dict | None:
    """Parse & validate JSON from LLM text, calling *repair_fn* once if malformed or incomplete."""
    candidate = repair_json_syntax(raw_text)
    missing = [k for k in required_keys if candidate is None or k not in candidate]

    if (candidate is None or missing) and repair_fn is not None:
        try:
            repaired_text = repair_fn(raw_text, missing)
            candidate = repair_json_syntax(repaired_text)
        except Exception:
            candidate = None

    if candidate is None:
        return None

    if defaults:
        for key, val in defaults.items():
            candidate.setdefault(key, val)
    return candidate
