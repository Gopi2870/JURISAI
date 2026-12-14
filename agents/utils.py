"""Shared utility helpers for JURISAI agents."""

import json
import re
from typing import Any


def extract_json_block(text: str) -> dict[str, Any] | None:
    """
    Extract a JSON object from an LLM response string.

    Supports ```json { ... } ``` fences, generic ``` { ... } ``` fences,
    or a top-level JSON object embedded in prose.
    Returns None if no valid JSON object is found.
    """
    if not text or not isinstance(text, str):
        return None

    # 1. Try fenced code blocks first
    for match in re.finditer(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL | re.IGNORECASE):
        try:
            parsed = json.loads(match.group(1))
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            continue

    # 2. Fallback: scan for balanced JSON object substrings
    decoder = json.JSONDecoder()
    for idx, ch in enumerate(text):
        if ch == "{":
            try:
                parsed, _ = decoder.raw_decode(text[idx:])
                if isinstance(parsed, dict):
                    return parsed
            except json.JSONDecodeError:
                continue

    return None
