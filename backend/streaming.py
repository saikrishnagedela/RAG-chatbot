"""
STREAMING HELPERS (Upgrade — Priority 1)
=========================================
Server-Sent Events (SSE) utilities so the chatbot can stream tokens
as they're generated, just like ChatGPT / Claude / Perplexity.

Provides:
    - `sse_format(event, data)` -> the wire format for one SSE message.
    - `stream_chunks(generator)`  -> Flask response that streams chunks.
    - `make_stream_response(text_or_iter)` -> convenience helper.

The generator is expected to yield strings (chunks of the answer).
"""

from __future__ import annotations

import json
from typing import Any, Iterable, Generator


def sse_format(event: str, data: Any) -> str:
    """Format a single Server-Sent Event."""
    if not isinstance(data, str):
        data = json.dumps(data, ensure_ascii=False, default=str)
    # Each line of data must not contain newlines -> escape them.
    data = data.replace("\r\n", "\\n").replace("\n", "\\n")
    return f"event: {event}\ndata: {data}\n\n"


def stream_response(generator: Iterable[str]) -> Generator[str, None, None]:
    """
    Wrap a chunk-iterable into SSE-formatted strings.
    Yields 'data: ...\\n\\n' per chunk plus a final 'done' event.
    """
    try:
        for chunk in generator:
            if not chunk:
                continue
            yield sse_format("token", chunk)
    except Exception as exc:  # noqa: BLE001
        yield sse_format("error", {"message": str(exc)})
    finally:
        yield sse_format("done", "[DONE]")


def make_stream_response(text_or_iter) -> Generator[str, None, None]:
    """
    Convenience helper:
        - If passed an iterable, stream each element as a token.
        - If passed a string, split into ~20-char tokens for a fake stream.
    """
    if isinstance(text_or_iter, str):
        # Naive word-streaming so the mock LLM also looks responsive.
        words = text_or_iter.split(" ")
        for i, w in enumerate(words):
            yield w + (" " if i < len(words) - 1 else "")
    else:
        yield from text_or_iter
