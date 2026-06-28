"""
LOGGING CONFIGURATION (v3.0.0)
==============================
Centralised, structured logging setup.

Why JSON?
    - Easier ingestion by log shippers (Loki, Datadog, CloudWatch).
    - Always includes request_id, user_id, duration_ms — no need to
      regex-parse plain text logs.

Activate by setting LOG_FORMAT=json (default: text).  Falls back
to the standard human-readable format in dev.
"""

from __future__ import annotations

import json
import logging
import os
import sys
import time
from datetime import datetime, timezone
from typing import Any, Dict


_DEFAULT_TEXT_FORMAT = (
    "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)


class JSONFormatter(logging.Formatter):
    """Emit each log record as a single-line JSON document."""

    # Standard LogRecord attributes we never want to serialise verbatim.
    _RESERVED = {
        "args", "asctime", "created", "exc_info", "exc_text", "filename",
        "funcName", "levelname", "levelno", "lineno", "message", "module",
        "msecs", "msg", "name", "pathname", "process", "processName",
        "relativeCreated", "stack_info", "thread", "threadName",
    }

    def format(self, record: logging.LogRecord) -> str:
        payload: Dict[str, Any] = {
            "ts":      datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
            "level":   record.levelname,
            "logger":  record.name,
            "msg":     record.getMessage(),
        }
        # Attach any extra= fields.
        for k, v in record.__dict__.items():
            if k not in self._RESERVED and not k.startswith("_"):
                try:
                    json.dumps(v)
                    payload[k] = v
                except (TypeError, ValueError):
                    payload[k] = str(v)
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False, default=str)


def configure_logging(level: str = "INFO") -> None:
    """Idempotent root-logger setup."""
    fmt = (os.getenv("LOG_FORMAT") or "text").lower()
    root = logging.getLogger()
    # Avoid duplicate handlers if called twice.
    if getattr(root, "_nflx_configured", False):
        return
    root.setLevel(getattr(logging, level.upper(), logging.INFO))
    for h in list(root.handlers):
        root.removeHandler(h)
    handler = logging.StreamHandler(stream=sys.stdout)
    if fmt == "json":
        handler.setFormatter(JSONFormatter())
    else:
        handler.setFormatter(logging.Formatter(_DEFAULT_TEXT_FORMAT))
    root.addHandler(handler)
    root._nflx_configured = True


def log_request(
    method: str, path: str, status: int, duration_ms: float, **extra
) -> None:
    """Helper used by Flask `after_request` to log each HTTP call."""
    logging.getLogger("netflix-rag.access").info(
        "%s %s → %d (%.1fms)",
        method, path, status, duration_ms,
        extra=extra,
    )


# ---------------------------------------------------------------------------
# Lightweight performance timer (context manager).
# ---------------------------------------------------------------------------
class Timer:
    """Measure elapsed wall time; logs on exit."""

    def __init__(self, label: str = "block", logger: logging.Logger | None = None):
        self.label = label
        self.log = logger or logging.getLogger("netflix-rag.perf")
        self.elapsed_ms = 0.0
        self._t0 = 0.0

    def __enter__(self):
        self._t0 = time.perf_counter()
        return self

    def __exit__(self, exc_type, exc, tb):
        self.elapsed_ms = (time.perf_counter() - self._t0) * 1000.0
        self.log.debug("%s took %.1fms", self.label, self.elapsed_ms)
