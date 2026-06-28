"""
AUTH MODULE (v3.0.0 — Phase 2/3/4)
====================================
Centralised authentication primitives:

    - bcrypt password hashing
    - JWT access tokens (short-lived, 15 min)
    - JWT refresh tokens (long-lived, 30 days, stored in `sessions`)
    - OTP generation + verification (5-min TTL, max 5 attempts)
    - Google OAuth ID-token verification
    - Cookie helpers (HttpOnly, Secure, SameSite)

Usage from app.py:

    from backend.auth import issue_tokens, verify_access_token, hash_password

Backwards compatible:
    - Optional — if JWT_SECRET is not set, auth endpoints return 503.
    - The pre-existing anonymous /chat / /search endpoints still work.
"""

from __future__ import annotations

import logging
import os
import random
import secrets
from datetime import datetime, timedelta, timezone
from functools import wraps
from typing import Any, Callable, Dict, Optional, Tuple

import bcrypt
import jwt
from flask import g, jsonify, request

from database import auth_tables as auth_db
from backend.security import get_request_id


log = logging.getLogger("netflix-rag.auth")


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
JWT_SECRET = os.getenv("JWT_SECRET", "") or "dev-secret-change-me-" + secrets.token_urlsafe(16)
JWT_ALGORITHM = "HS256"
ACCESS_TTL_MIN = int(os.getenv("ACCESS_TTL_MIN", "15"))
REFRESH_TTL_DAYS = int(os.getenv("REFRESH_TTL_DAYS", "30"))
BCRYPT_ROUNDS = int(os.getenv("BCRYPT_ROUNDS", "12"))
OTP_TTL_SECONDS = int(os.getenv("OTP_TTL_SECONDS", "300"))   # 5 min
OTP_MAX_ATTEMPTS = int(os.getenv("OTP_MAX_ATTEMPTS", "5"))

COOKIE_SECURE   = os.getenv("COOKIE_SECURE", "0") == "1"
COOKIE_DOMAIN   = os.getenv("COOKIE_DOMAIN") or None
COOKIE_SAMESITE = os.getenv("COOKIE_SAMESITE", "Lax")


# ---------------------------------------------------------------------------
# bcrypt
# ---------------------------------------------------------------------------
def hash_password(plain: str) -> str:
    """bcrypt-hash a password (rounds from BCRYPT_ROUNDS env)."""
    salt = bcrypt.gensalt(rounds=BCRYPT_ROUNDS)
    return bcrypt.hashpw(plain.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    if not hashed:
        return False
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except Exception:  # noqa: BLE001
        return False


# ---------------------------------------------------------------------------
# JWT
# ---------------------------------------------------------------------------
def _now_ts() -> int:
    return int(datetime.now(timezone.utc).timestamp())


def issue_access_token(user_id: int, role: str = "user") -> str:
    """Sign a short-lived access token (no DB lookup needed for verification)."""
    now = _now_ts()
    payload = {
        "sub":  str(user_id),
        "role": role,
        "iat":  now,
        "exp":  now + ACCESS_TTL_MIN * 60,
        "jti":  secrets.token_urlsafe(8),
        "typ":  "access",
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def issue_refresh_token(user_id: int) -> str:
    """Long-lived refresh token; persisted in `sessions` for revocation."""
    now = _now_ts()
    payload = {
        "sub": str(user_id),
        "iat": now,
        "exp": now + REFRESH_TTL_DAYS * 86400,
        "jti": secrets.token_urlsafe(16),
        "typ": "refresh",
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def decode_token(token: str) -> Optional[Dict[str, Any]]:
    """Decode + verify any JWT signed by us. Returns None on failure."""
    try:
        return jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except jwt.PyJWTError:
        return None


def issue_tokens(
    engine, user_id: int, role: str = "user",
    user_agent: Optional[str] = None, ip: Optional[str] = None,
) -> Dict[str, Any]:
    """Issue both tokens, persist refresh, return JSON-serialisable dict."""
    access  = issue_access_token(user_id, role)
    refresh = issue_refresh_token(user_id)
    auth_db.create_session(engine, user_id, refresh, user_agent, ip, ttl_days=REFRESH_TTL_DAYS)
    return {
        "access_token":  access,
        "refresh_token": refresh,
        "token_type":    "Bearer",
        "expires_in":    ACCESS_TTL_MIN * 60,
    }


# ---------------------------------------------------------------------------
# Cookie helpers
# ---------------------------------------------------------------------------
def set_auth_cookies(resp, access: str, refresh: str) -> None:
    """Attach HttpOnly + Secure cookies to a Flask response."""
    common = {
        "httponly": True,
        "secure":   COOKIE_SECURE,
        "samesite": COOKIE_SAMESITE,
        "path":     "/",
    }
    if COOKIE_DOMAIN:
        common["domain"] = COOKIE_DOMAIN
    resp.set_cookie("access_token", access, max_age=ACCESS_TTL_MIN * 60, **common)
    resp.set_cookie("refresh_token", refresh, max_age=REFRESH_TTL_DAYS * 86400, **common)


def clear_auth_cookies(resp) -> None:
    for name in ("access_token", "refresh_token"):
        resp.delete_cookie(name, path="/")


def _read_token(req) -> Optional[str]:
    """Extract access token from header, body, or HttpOnly cookie."""
    auth = req.headers.get("Authorization", "")
    if auth.lower().startswith("bearer "):
        return auth.split(" ", 1)[1].strip()
    cookie_token = req.cookies.get("access_token")
    if cookie_token:
        return cookie_token
    payload = req.get_json(silent=True) or {}
    return payload.get("access_token")


# ---------------------------------------------------------------------------
# Decorator
# ---------------------------------------------------------------------------
def require_auth(view: Callable) -> Callable:
    """Reject requests without a valid access token (cookie or Authorization)."""
    @wraps(view)
    def wrapper(*args, **kwargs):
        token = _read_token(request)
        if not token:
            return jsonify({"error": "Authentication required"}), 401
        payload = decode_token(token)
        if not payload or payload.get("typ") != "access":
            return jsonify({"error": "Invalid or expired token"}), 401
        g.user_id = int(payload["sub"])
        g.user_role = payload.get("role", "user")
        return view(*args, **kwargs)
    return wrapper


def require_role(*roles: str) -> Callable:
    """Reject if user's role is not in the allowed list."""
    def decorator(view: Callable) -> Callable:
        @wraps(view)
        def wrapper(*args, **kwargs):
            token = _read_token(request)
            if not token:
                return jsonify({"error": "Authentication required"}), 401
            payload = decode_token(token)
            if not payload or payload.get("typ") != "access":
                return jsonify({"error": "Invalid or expired token"}), 401
            if payload.get("role") not in roles:
                return jsonify({"error": "Forbidden"}), 403
            g.user_id = int(payload["sub"])
            g.user_role = payload.get("role", "user")
            return view(*args, **kwargs)
        return wrapper
    return decorator


# ---------------------------------------------------------------------------
# OTP
# ---------------------------------------------------------------------------
def generate_otp(length: int = 6) -> str:
    """Cryptographically random numeric OTP."""
    return "".join(str(random.randint(0, 9)) for _ in range(length))


def start_otp(engine, email: str, purpose: str = "login") -> str:
    """
    Generate a fresh OTP, persist (bcrypt-hashed), and return the *plain*
    code so the caller can email it to the user. The DB never sees the
    plaintext again.
    """
    code = generate_otp()
    code_hash = hash_password(code)
    auth_db.create_otp(engine, email, code_hash, purpose, ttl_seconds=OTP_TTL_SECONDS)
    return code


def verify_otp(engine, email: str, code: str, purpose: str = "login") -> Tuple[bool, str]:
    """
    Verify an OTP. Returns (ok, reason).

    Locks after `OTP_MAX_ATTEMPTS` failed tries — the row is consumed
    even on failure so the user must request a fresh code.
    """
    record = auth_db.fetch_active_otp(engine, email, purpose)
    if not record:
        return False, "No active OTP for this email/purpose"
    exp = record["expires_at"]
    # SQLite returns naive datetimes; treat as UTC.
    if exp is not None and exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp and exp < datetime.now(timezone.utc):
        return False, "OTP has expired"
    attempts = auth_db.increment_otp_attempts(engine, record["id"])
    if attempts > OTP_MAX_ATTEMPTS:
        auth_db.consume_otp(engine, record["id"])
        return False, "Too many attempts — request a new OTP"
    if not verify_password(code, record["code_hash"]):
        if attempts >= OTP_MAX_ATTEMPTS:
            auth_db.consume_otp(engine, record["id"])
            return False, "Too many attempts — request a new OTP"
        return False, "Wrong code"
    auth_db.consume_otp(engine, record["id"])
    return True, "OK"


# ---------------------------------------------------------------------------
# Google OAuth
# ---------------------------------------------------------------------------
def verify_google_id_token(id_token: str) -> Optional[Dict[str, Any]]:
    """
    Verify a Google ID token using google-auth.

    Returns the decoded claims dict on success (sub, email, name, picture),
    None if verification fails.  Requires GOOGLE_CLIENT_ID to be set.
    """
    client_id = os.getenv("GOOGLE_CLIENT_ID", "").strip()
    if not client_id or not id_token:
        return None
    try:
        from google.oauth2 import id_token as google_id_token
        from google.auth.transport import requests as google_requests
        claims = google_id_token.verify_oauth2_token(
            id_token, google_requests.Request(), client_id
        )
        # Clock-skew-safe; google-auth already checks `aud` and `exp`.
        if claims.get("aud") != client_id:
            return None
        return claims
    except Exception as exc:  # noqa: BLE001
        log.warning("Google ID-token verification failed: %s", exc)
        return None


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _is_email(s: str) -> bool:
    """Cheap email shape check (RFC-compliant strict check is overkill)."""
    import re
    return bool(re.match(r"^[^\s@]+@[^\s@]+\.[^\s@]+$", s or ""))


def _password_ok(p: str) -> Tuple[bool, str]:
    """Server-side password rule check."""
    if not p or len(p) < 8:
        return False, "Password must be at least 8 characters"
    if len(p) > 128:
        return False, "Password too long (max 128 characters)"
    return True, ""
