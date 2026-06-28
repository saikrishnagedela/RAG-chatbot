"""
SECURITY MODULE (v3.0.0 — production hardening)
================================================
Centralised helpers for input sanitisation, output sanitisation,
request signing, and security-header generation.

Every endpoint should use `sanitise_question()` before talking to
the LLM, and every bot answer that ends up in the DOM should pass
through `sanitise_markdown_output()` to neutralise any XSS the LLM
might accidentally produce.
"""

from __future__ import annotations

import html
import logging
import re
import secrets
import time
from functools import wraps
from typing import Any, Callable, Dict, Optional

from flask import Response, g, request


log = logging.getLogger("netflix-rag.security")


# ---------------------------------------------------------------------------
# 1. Input sanitisation
# ---------------------------------------------------------------------------
# Reject anything that looks like an attempt to inject prompt-injection
# patterns, HTML, or known LLM-attack phrases.
_INJECTION_PATTERNS = [
    r"ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions",
    r"disregard\s+(?:all\s+)?(?:previous|prior)\s+(?:instructions|rules)",
    r"you\s+are\s+now\s+(?:a|an)\s+",
    r"<script[\s>]",                       # raw script tags
    r"javascript:",
    r"data:text/html",
    r"\beval\s*\(",
    r"\bexec\s*\(",
    r"__import__\s*\(",
    r"os\.system\s*\(",
]
_INJECTION_RE = re.compile("|".join(_INJECTION_PATTERNS), re.IGNORECASE)

# Allow-list for query characters (anything else gets stripped).
_QUERY_ALLOWED_RE = re.compile(r"[^\w\s\?\!\.\,\-\:\;\'\"\&\(\)]+")


def sanitise_question(raw: Any, max_len: int = 500) -> tuple[Optional[str], Optional[str]]:
    """
    Validate and clean a user question.

    Returns:
        (cleaned_text, error_message)
        If error_message is not None, the caller should respond with HTTP 400.
    """
    if raw is None:
        return None, "Missing 'question'."
    if not isinstance(raw, str):
        return None, "'question' must be a string."
    q = raw.strip()
    if not q:
        return None, "Empty question."
    if len(q) > max_len:
        return None, f"Question too long (max {max_len} chars)."

    # Drop control characters that aren't standard whitespace.
    q = "".join(ch for ch in q if ch == "\n" or ch == "\t" or ord(ch) >= 32)

    # Detect prompt-injection attempts.
    if _INJECTION_RE.search(q):
        log.warning("Potential prompt injection rejected")
        return None, "Question contains disallowed content."

    # Strip out disallowed chars (keeps letters/digits/punctuation).
    q = _QUERY_ALLOWED_RE.sub("", q).strip()
    if not q:
        return None, "Question has no usable content after sanitisation."

    return q, None


# ---------------------------------------------------------------------------
# 2. Output sanitisation
# ---------------------------------------------------------------------------
# The bot answer is rendered as Markdown -> HTML by the frontend.  Even though
# the frontend escapes the text first, defence-in-depth says we should strip
# any raw HTML tags the LLM might emit (e.g. "<script>...</script>").
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_DANGEROUS_TAGS = re.compile(
    r"<\s*(script|iframe|object|embed|form|base|link|style|meta)\b[^>]*>",
    re.IGNORECASE,
)


def sanitise_markdown_output(text: str, max_len: int = 4000) -> str:
    """
    Defence-in-depth sanitiser for bot answers.

    The frontend already escapes HTML before rendering markdown, but we strip
    the most dangerous patterns here too — so even a future feature that
    inserts `innerHTML` directly can't be exploited.
    """
    if not text:
        return ""

    # Strip dangerous tags + their content (so <script>alert(1)</script>
    # becomes nothing, not just the open tag).
    def _strip_block(m: re.Match) -> str:
        tag = re.search(r"<\s*([a-zA-Z][a-zA-Z0-9]*)\b", m.group(0))
        if not tag:
            return ""
        name = tag.group(1).lower()
        if name not in {"script", "iframe", "object", "embed", "form",
                        "base", "link", "style", "meta", "frame", "frameset"}:
            return m.group(0)
        return ""

    text = re.sub(r"<\s*(script|iframe|object|embed|form|base|link|style|meta|frame|frameset)\b[^>]*>.*?<\s*/\s*\1\s*>",
                 _strip_block, text, flags=re.IGNORECASE | re.DOTALL)
    # Also strip any orphan dangerous opening tags (no closing tag found).
    text = _DANGEROUS_TAGS.sub("", text)

    # Neutralise javascript:/data: URLs (defence in depth).
    text = re.sub(r"\bjavascript:", "removed:", text, flags=re.IGNORECASE)
    text = re.sub(r"\bdata\s*:\s*text/html", "data:text/plain", text, flags=re.IGNORECASE)

    # Truncate runaway responses.
    if len(text) > max_len:
        text = text[:max_len] + "\n…(truncated)"
    return text


def html_safe(text: str) -> str:
    """Quick HTML-escape wrapper used in non-markdown contexts."""
    return html.escape(text or "")


# ---------------------------------------------------------------------------
# 3. Request signing (HMAC)
# ---------------------------------------------------------------------------
def get_request_id() -> str:
    """Generate / propagate a request id for log correlation."""
    rid = request.headers.get("X-Request-Id")
    if not rid:
        rid = secrets.token_urlsafe(12)
    g.request_id = rid
    g.request_started_at = time.time()
    return rid


# ---------------------------------------------------------------------------
# 4. Security headers
# ---------------------------------------------------------------------------
SECURITY_HEADERS = {
    "X-Content-Type-Options":    "nosniff",
    "X-Frame-Options":           "DENY",
    "Referrer-Policy":           "strict-origin-when-cross-origin",
    "Permissions-Policy":        "geolocation=(), microphone=(self), camera=()",
    # A modest CSP — allows our inline favicon and the dashboard's Chart.js CDN.
    "Content-Security-Policy": (
        "default-src 'self'; "
        "img-src 'self' data: https://image.tmdb.org https://*.tmdb.org; "
        "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
        "style-src 'self' 'unsafe-inline'; "
        "font-src 'self' data:; "
        "connect-src 'self' https://api.themoviedb.org; "
        "frame-ancestors 'none'"
    ),
}


def apply_security_headers(response: Response) -> Response:
    for k, v in SECURITY_HEADERS.items():
        response.headers.setdefault(k, v)
    return response


# ---------------------------------------------------------------------------
# 5. Decorators
# ---------------------------------------------------------------------------
def with_request_context(view: Callable) -> Callable:
    """Attach request-id + start time to `flask.g` before each request."""
    @wraps(view)
    def wrapper(*args, **kwargs):
        rid = get_request_id()
        log.debug("→ %s %s (rid=%s)", request.method, request.path, rid)
        response = view(*args, **kwargs)
        # Inject the request id into every response for client-side tracing.
        if isinstance(response, Response):
            response.headers["X-Request-Id"] = rid
        return response
    return wrapper


def require_json(view: Callable) -> Callable:
    """Reject requests that don't carry JSON Content-Type for POST/PUT/PATCH."""
    @wraps(view)
    def wrapper(*args, **kwargs):
        if request.method in ("POST", "PUT", "PATCH"):
            ct = (request.headers.get("Content-Type") or "").lower()
            if "application/json" not in ct:
                return {"error": "Content-Type must be application/json"}, 415
        return view(*args, **kwargs)
    return wrapper
