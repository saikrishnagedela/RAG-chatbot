"""
AUTH + USER-DATA TABLES (v3.0.0 — Phase 2/4/8)
================================================
Adds the following user-facing tables:

    users              — registered accounts (email + bcrypt password hash)
    sessions           — active JWT refresh tokens (for revocation)
    otp_codes          — email OTP (5-min TTL, max 5 attempts)
    watchlist          — titles the user has flagged to watch later
    favorites          — alias / explicit "favourite" mark
    bookmarks          — bookmarked chat messages
    saved_chats        — named chat sessions the user wants to keep
    oauth_accounts     — third-party OAuth (Google) account links

Backwards compatible:
    - Uses Integer PKs (works on SQLite + PostgreSQL).
    - Schema created lazily via `ensure_auth_tables(engine)`.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional, List, Dict, Any

from sqlalchemy import (
    Column, Integer, String, Text, DateTime, Boolean, Float, Index,
)
from sqlalchemy.engine import Engine


from database.db_manager import metadata  # share MetaData catalogue


# ---------------------------------------------------------------------------
# Schema
# ---------------------------------------------------------------------------
from sqlalchemy import Table as _Table


def _now() -> datetime:
    return datetime.now(timezone.utc)


users_table = _Table(
    "users",
    metadata,
    Column("id",            Integer, primary_key=True, autoincrement=True),
    Column("email",         String(255), unique=True, nullable=False, index=True),
    Column("password_hash", String(255), nullable=True),     # null for OAuth-only
    Column("display_name",  String(120), nullable=False, default="Netflix Viewer"),
    Column("avatar_url",    String(500)),
    Column("role",          String(20),  nullable=False, default="user"),  # user|admin
    Column("email_verified", Boolean,    nullable=False, default=False),
    Column("created_at",    DateTime(timezone=True), nullable=False, default=_now),
    Column("last_login_at", DateTime(timezone=True)),
)


sessions_table = _Table(
    "sessions",
    metadata,
    Column("id",            Integer, primary_key=True, autoincrement=True),
    Column("user_id",       Integer, nullable=False, index=True),
    Column("refresh_token", String(255), unique=True, nullable=False, index=True),
    Column("user_agent",    String(255)),
    Column("ip_address",    String(64)),
    Column("expires_at",    DateTime(timezone=True), nullable=False),
    Column("created_at",    DateTime(timezone=True), nullable=False, default=_now),
)


otp_codes_table = _Table(
    "otp_codes",
    metadata,
    Column("id",         Integer, primary_key=True, autoincrement=True),
    Column("email",      String(255), nullable=False, index=True),
    Column("purpose",    String(40),  nullable=False),    # 'login' | 'reset' | 'verify'
    Column("code_hash",  String(255), nullable=False),    # bcrypt hash of the OTP
    Column("attempts",   Integer, nullable=False, default=0),
    Column("expires_at", DateTime(timezone=True), nullable=False),
    Column("consumed",   Boolean, nullable=False, default=False),
    Column("created_at", DateTime(timezone=True), nullable=False, default=_now),
    Index("idx_otp_email_purpose", "email", "purpose"),
)


watchlist_table = _Table(
    "watchlist",
    metadata,
    Column("id",          Integer, primary_key=True, autoincrement=True),
    Column("user_id",     Integer, nullable=False, index=True),
    Column("show_id",     String, nullable=False),
    Column("title",       String, nullable=False),
    Column("year",        Integer),
    Column("rating",      String(20)),
    Column("country",     String(120)),
    Column("genre",       String(255)),
    Column("description", Text),
    Column("score",       Float),
    Column("created_at",  DateTime(timezone=True), nullable=False, default=_now),
    Index("idx_watch_user_show", "user_id", "show_id", unique=True),
)


favorites_table = _Table(
    "favorites",
    metadata,
    Column("id",          Integer, primary_key=True, autoincrement=True),
    Column("user_id",     Integer, nullable=False, index=True),
    Column("show_id",     String, nullable=False),
    Column("title",       String, nullable=False),
    Column("year",        Integer),
    Column("rating",      String(20)),
    Column("country",     String(120)),
    Column("genre",       String(255)),
    Column("description", Text),
    Column("score",       Float),
    Column("created_at",  DateTime(timezone=True), nullable=False, default=_now),
    Index("idx_fav_user_show", "user_id", "show_id", unique=True),
)


saved_chats_table = _Table(
    "saved_chats",
    metadata,
    Column("id",         Integer, primary_key=True, autoincrement=True),
    Column("user_id",    Integer, nullable=False, index=True),
    Column("title",      String(255), nullable=False),
    Column("messages",   Text, nullable=False),       # JSON blob
    Column("created_at", DateTime(timezone=True), nullable=False, default=_now),
)


oauth_accounts_table = _Table(
    "oauth_accounts",
    metadata,
    Column("id",            Integer, primary_key=True, autoincrement=True),
    Column("user_id",       Integer, nullable=False, index=True),
    Column("provider",      String(40), nullable=False),       # 'google'
    Column("provider_uid",  String(255), nullable=False),     # google 'sub'
    Column("email",         String(255)),
    Column("created_at",    DateTime(timezone=True), nullable=False, default=_now),
    Index("idx_oauth_provider_uid", "provider", "provider_uid", unique=True),
)


# ---------------------------------------------------------------------------
# Ensure / engine
# ---------------------------------------------------------------------------
def ensure_auth_tables(engine: Engine) -> None:
    """Create all auth tables if they don't exist."""
    metadata.create_all(engine, tables=[
        users_table, sessions_table, otp_codes_table,
        watchlist_table, favorites_table, saved_chats_table,
        oauth_accounts_table,
    ])


# ---------------------------------------------------------------------------
# Users CRUD
# ---------------------------------------------------------------------------
def create_user(
    engine: Engine, email: str, password_hash: str,
    display_name: str = "Netflix Viewer", role: str = "user",
) -> int:
    with engine.begin() as conn:
        result = conn.execute(
            users_table.insert().values(
                email=email.lower().strip(),
                password_hash=password_hash,
                display_name=display_name,
                role=role,
                email_verified=False,
                created_at=_now(),
            )
        )
        return int(result.inserted_primary_key[0])


def get_user_by_email(engine: Engine, email: str) -> Optional[Dict[str, Any]]:
    with engine.connect() as conn:
        row = conn.execute(
            users_table.select().where(users_table.c.email == email.lower().strip())
        ).fetchone()
        return dict(row._mapping) if row else None


def get_user_by_id(engine: Engine, user_id: int) -> Optional[Dict[str, Any]]:
    with engine.connect() as conn:
        row = conn.execute(
            users_table.select().where(users_table.c.id == int(user_id))
        ).fetchone()
        return dict(row._mapping) if row else None


def update_last_login(engine: Engine, user_id: int) -> None:
    with engine.begin() as conn:
        conn.execute(
            users_table.update()
            .where(users_table.c.id == int(user_id))
            .values(last_login_at=_now())
        )


def set_email_verified(engine: Engine, user_id: int) -> None:
    with engine.begin() as conn:
        conn.execute(
            users_table.update()
            .where(users_table.c.id == int(user_id))
            .values(email_verified=True)
        )


# ---------------------------------------------------------------------------
# Sessions / Refresh tokens
# ---------------------------------------------------------------------------
def create_session(
    engine: Engine, user_id: int, refresh_token: str,
    user_agent: Optional[str] = None, ip: Optional[str] = None,
    ttl_days: int = 30,
) -> int:
    with engine.begin() as conn:
        result = conn.execute(
            sessions_table.insert().values(
                user_id=user_id,
                refresh_token=refresh_token,
                user_agent=user_agent,
                ip_address=ip,
                expires_at=_now() + timedelta(days=ttl_days),
                created_at=_now(),
            )
        )
        return int(result.inserted_primary_key[0])


def find_session(engine: Engine, refresh_token: str) -> Optional[Dict[str, Any]]:
    with engine.connect() as conn:
        row = conn.execute(
            sessions_table.select().where(sessions_table.c.refresh_token == refresh_token)
        ).fetchone()
        if not row:
            return None
        d = dict(row._mapping)
        exp = d.get("expires_at")
        if exp is not None:
            # SQLite returns naive datetimes — treat as UTC for comparison.
            if exp.tzinfo is None:
                from datetime import timezone as _tz
                exp = exp.replace(tzinfo=_tz.utc)
            if exp < _now():
                return None
        return d


def delete_session(engine: Engine, refresh_token: str) -> int:
    with engine.begin() as conn:
        result = conn.execute(
            sessions_table.delete().where(sessions_table.c.refresh_token == refresh_token)
        )
        return int(result.rowcount or 0)


def delete_user_sessions(engine: Engine, user_id: int) -> int:
    with engine.begin() as conn:
        result = conn.execute(
            sessions_table.delete().where(sessions_table.c.user_id == int(user_id))
        )
        return int(result.rowcount or 0)


# ---------------------------------------------------------------------------
# OTP CRUD
# ---------------------------------------------------------------------------
def create_otp(
    engine: Engine, email: str, code_hash: str, purpose: str = "login",
    ttl_seconds: int = 300,
) -> int:
    """Insert a fresh OTP, invalidating any prior un-consumed ones for the
    same email + purpose."""
    with engine.begin() as conn:
        conn.execute(
            otp_codes_table.delete()
            .where(otp_codes_table.c.email == email.lower().strip())
            .where(otp_codes_table.c.purpose == purpose)
            .where(otp_codes_table.c.consumed == False)  # noqa: E712
        )
        result = conn.execute(
            otp_codes_table.insert().values(
                email=email.lower().strip(),
                purpose=purpose,
                code_hash=code_hash,
                attempts=0,
                expires_at=_now() + timedelta(seconds=ttl_seconds),
                consumed=False,
                created_at=_now(),
            )
        )
        return int(result.inserted_primary_key[0])


def fetch_active_otp(
    engine: Engine, email: str, purpose: str = "login"
) -> Optional[Dict[str, Any]]:
    with engine.connect() as conn:
        row = conn.execute(
            otp_codes_table.select()
            .where(otp_codes_table.c.email == email.lower().strip())
            .where(otp_codes_table.c.purpose == purpose)
            .where(otp_codes_table.c.consumed == False)  # noqa: E712
            .order_by(otp_codes_table.c.created_at.desc())
            .limit(1)
        ).fetchone()
        return dict(row._mapping) if row else None


def increment_otp_attempts(engine: Engine, otp_id: int) -> int:
    with engine.begin() as conn:
        conn.execute(
            otp_codes_table.update()
            .where(otp_codes_table.c.id == int(otp_id))
            .values(attempts=otp_codes_table.c.attempts + 1)
        )
        row = conn.execute(
            otp_codes_table.select().where(otp_codes_table.c.id == int(otp_id))
        ).fetchone()
        return int(row._mapping["attempts"]) if row else 0


def consume_otp(engine: Engine, otp_id: int) -> None:
    with engine.begin() as conn:
        conn.execute(
            otp_codes_table.update()
            .where(otp_codes_table.c.id == int(otp_id))
            .values(consumed=True)
        )


# ---------------------------------------------------------------------------
# Watchlist / Favorites
# ---------------------------------------------------------------------------
def _save_to(table, engine: Engine, user_id: int, item: Dict[str, Any]) -> int:
    with engine.begin() as conn:
        existing = conn.execute(
            table.select()
            .where(table.c.user_id == int(user_id))
            .where(table.c.show_id == item["show_id"])
        ).fetchone()
        if existing:
            return int(existing._mapping["id"])
        result = conn.execute(
            table.insert().values(
                user_id=int(user_id),
                show_id=item["show_id"],
                title=item.get("title", ""),
                year=item.get("year"),
                rating=item.get("rating"),
                country=item.get("country"),
                genre=item.get("genre"),
                description=item.get("description"),
                score=item.get("score"),
                created_at=_now(),
            )
        )
        return int(result.inserted_primary_key[0])


def _list_for(table, engine: Engine, user_id: int) -> List[Dict[str, Any]]:
    with engine.connect() as conn:
        rows = conn.execute(
            table.select()
            .where(table.c.user_id == int(user_id))
            .order_by(table.c.created_at.desc())
        ).fetchall()
        out = []
        for r in rows:
            d = dict(r._mapping)
            d["created_at"] = d["created_at"].isoformat() if d.get("created_at") else None
            out.append(d)
        return out


def _remove_from(table, engine: Engine, user_id: int, show_id: str) -> bool:
    with engine.begin() as conn:
        result = conn.execute(
            table.delete()
            .where(table.c.user_id == int(user_id))
            .where(table.c.show_id == show_id)
        )
        return result.rowcount > 0


def add_to_watchlist(engine, user_id, item):    return _save_to(watchlist_table, engine, user_id, item)
def list_watchlist(engine, user_id):            return _list_for(watchlist_table, engine, user_id)
def remove_from_watchlist(engine, user_id, sid):return _remove_from(watchlist_table, engine, user_id, sid)

def add_to_favorites(engine, user_id, item):    return _save_to(favorites_table, engine, user_id, item)
def list_favorites(engine, user_id):            return _list_for(favorites_table, engine, user_id)
def remove_from_favorites(engine, user_id, sid):return _remove_from(favorites_table, engine, user_id, sid)


# ---------------------------------------------------------------------------
# Saved chats
# ---------------------------------------------------------------------------
def save_chat(engine: Engine, user_id: int, title: str, messages_json: str) -> int:
    with engine.begin() as conn:
        result = conn.execute(
            saved_chats_table.insert().values(
                user_id=int(user_id), title=title, messages=messages_json,
                created_at=_now(),
            )
        )
        return int(result.inserted_primary_key[0])


def list_saved_chats(engine: Engine, user_id: int) -> List[Dict[str, Any]]:
    with engine.connect() as conn:
        rows = conn.execute(
            saved_chats_table.select()
            .where(saved_chats_table.c.user_id == int(user_id))
            .order_by(saved_chats_table.c.created_at.desc())
        ).fetchall()
        return [{
            "id": r._mapping["id"],
            "title": r._mapping["title"],
            "created_at": r._mapping["created_at"].isoformat()
                if r._mapping["created_at"] else None,
            "message_count": len(__import__("json").loads(r._mapping["messages"])),
        } for r in rows]


def delete_saved_chat(engine: Engine, user_id: int, chat_id: int) -> bool:
    with engine.begin() as conn:
        result = conn.execute(
            saved_chats_table.delete()
            .where(saved_chats_table.c.user_id == int(user_id))
            .where(saved_chats_table.c.id == int(chat_id))
        )
        return result.rowcount > 0


# ---------------------------------------------------------------------------
# OAuth
# ---------------------------------------------------------------------------
def link_oauth_account(
    engine: Engine, user_id: int, provider: str,
    provider_uid: str, email: Optional[str] = None,
) -> int:
    with engine.begin() as conn:
        existing = conn.execute(
            oauth_accounts_table.select()
            .where(oauth_accounts_table.c.provider == provider)
            .where(oauth_accounts_table.c.provider_uid == provider_uid)
        ).fetchone()
        if existing:
            return int(existing._mapping["id"])
        result = conn.execute(
            oauth_accounts_table.insert().values(
                user_id=user_id, provider=provider,
                provider_uid=provider_uid, email=email,
                created_at=_now(),
            )
        )
        return int(result.inserted_primary_key[0])


def find_oauth_account(
    engine: Engine, provider: str, provider_uid: str
) -> Optional[Dict[str, Any]]:
    with engine.connect() as conn:
        row = conn.execute(
            oauth_accounts_table.select()
            .where(oauth_accounts_table.c.provider == provider)
            .where(oauth_accounts_table.c.provider_uid == provider_uid)
        ).fetchone()
        return dict(row._mapping) if row else None
