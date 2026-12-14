"""Server-Sent Events (SSE) formatting and chunk streaming helpers."""

import json
from typing import Iterable, Iterator

from flask import Response, stream_with_context


def format_sse(event: str, payload: dict) -> str:
    """Format a named event and JSON payload according to the SSE specification."""
    return f"event: {event}\ndata: {json.dumps(payload)}\n\n"


def iter_text_chunks(text: str, chunk_size: int = 40) -> Iterator[str]:
    """Yield word-aligned chunks from ``text`` for smooth incremental SSE delivery."""
    content = text or ""
    if not content:
        return

    step = max(8, int(chunk_size))
    idx = 0
    total = len(content)
    while idx < total:
        end = min(total, idx + step)
        if end < total and not content[end].isspace():
            space_pos = content.rfind(" ", idx + 1, end)
            if space_pos > idx:
                end = space_pos + 1
        yield content[idx:end]
        idx = end


def build_sse_response(events: Iterable[str]) -> Response:
    """Wrap an SSE string iterator in a Flask streaming Response."""
    return Response(
        stream_with_context(events),
        mimetype="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )
