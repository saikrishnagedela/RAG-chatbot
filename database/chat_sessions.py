"""
CHAT SESSIONS (v4.0.0 — Phase 1: Chat History)
================================================
Persistent, user-bound chat sessions inspired by ChatGPT.

Two tables:
    chat_sessions  — one row per "conversation" (id, user_id, title, pinned, …)
    chat_messages  — one row per message (user/bot, content, sources_json, …)

Backwards compatibility:
    - New tables only — `chat_history` and `saved_chats` remain untouched.
    - Anonymous /guest users continue to use the in-process `backend.memory`.
    - Authenticated users can promote to a persistent session by POSTing
      to /api/chats.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import (
    Column, Integer, String, Text, DateTime, Boolean, Index,
)
from sqlalchemy.engine import Engine


from database.db_manager import metadata  # share MetaData catalogue
from sqlalchemy import Table as _Table


def _now() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# Schema
# ---------------------------------------------------------------------------
chat_sessions_table = _Table(
    "chat_sessions",
    metadata,
    Column("id",         Integer, primary_key=True, autoincrement=True),
    Column("user_id",    Integer, nullable=False, index=True),
    Column("title",      String(255), nullable=False, default="New chat"),
    Column("pinned",     Boolean, nullable=False, default=False),
    Column("archived",   Boolean, nullable=False, default=False),
    Column("message_count", Integer, nullable=False, default=0),
    Column("preview",    String(255)),                    # first user message
    Column("created_at", DateTime(timezone=True), nullable=False, default=_now),
    Column("updated_at", DateTime(timezone=True), nullable=False, default=_now,
           onupdate=_now),
    Index("idx_chatsess_user_updated", "user_id", "updated_at"),
    Index("idx_chatsess_user_pinned",  "user_id", "pinned", "updated_at"),
)


chat_messages_table = _Table(
    "chat_messages",
    metadata,
    Column("id",            Integer, primary_key=True, autoincrement=True),
    Column("session_id",    Integer, nullable=False, index=True),
    Column("role",          String(20), nullable=False),    # 'user' | 'bot' | 'system'
    Column("content",       Text, nullable=False),
    Column("sources_json",  Text),                          # JSON array of citation objects
    Column("feedback",      String(20)),                    # 'like' | 'dislike' | NULL
    Column("tokens",        Integer),                       # optional LLM token count
    Column("created_at",    DateTime(timezone=True), nullable=False, default=_now),
    Index("idx_chatmsg_session_time", "session_id", "created_at"),
)


# ---------------------------------------------------------------------------
# Bootstrap
# ---------------------------------------------------------------------------
def ensure_chat_sessions_tables(engine: Engine) -> None:
    """Create chat_sessions + chat_messages tables if they don't exist."""
    metadata.create_all(
        engine,
        tables=[chat_sessions_table, chat_messages_table],
    )


# ---------------------------------------------------------------------------
# Sessions CRUD
# ---------------------------------------------------------------------------
def create_session(
    engine: Engine,
    user_id: int,
    title: str = "New chat",
    preview: Optional[str] = None,
) -> int:
    with engine.begin() as conn:
        result = conn.execute(
            chat_sessions_table.insert().values(
                user_id=int(user_id),
                title=title,
                pinned=False,
                archived=False,
                message_count=0,
                preview=preview,
                created_at=_now(),
                updated_at=_now(),
            )
        )
        return int(result.inserted_primary_key[0])


def get_session(engine: Engine, session_id: int, user_id: int) -> Optional[Dict[str, Any]]:
    with engine.connect() as conn:
        row = conn.execute(
            chat_sessions_table.select()
            .where(chat_sessions_table.c.id == int(session_id))
            .where(chat_sessions_table.c.user_id == int(user_id))
        ).fetchone()
        if not row:
            return None
        d = dict(row._mapping)
        _iso(d, "created_at")
        _iso(d, "updated_at")
        return d


def _to_naive(dt):
    """Strip timezone info so all DB-comparison values are consistent."""
    if dt is None:
        return None
    if hasattr(dt, "tzinfo") and dt.tzinfo is not None:
        try:
            return dt.replace(tzinfo=None)
        except Exception:
            return dt
    return dt


def list_sessions(
    engine: Engine,
    user_id: int,
    limit: int = 50,
    offset: int = 0,
    search: Optional[str] = None,
    include_archived: bool = False,
) -> List[Dict[str, Any]]:
    """List a user's chat sessions, newest updated first, with optional
    search by title or preview substring."""
    with engine.connect() as conn:
        stmt = (
            chat_sessions_table.select()
            .where(chat_sessions_table.c.user_id == int(user_id))
        )
        if not include_archived:
            stmt = stmt.where(chat_sessions_table.c.archived == False)  # noqa: E712
        if search:
            like = f"%{search.lower()}%"
            from sqlalchemy import or_, func
            stmt = stmt.where(
                or_(
                    func.lower(chat_sessions_table.c.title).like(like),
                    func.lower(chat_sessions_table.c.preview).like(like),
                )
            )
        # Pinned always float to the top.
        stmt = stmt.order_by(
            chat_sessions_table.c.pinned.desc(),
            chat_sessions_table.c.updated_at.desc(),
        ).limit(limit).offset(offset)
        out = []
        for row in conn.execute(stmt).fetchall():
            d = dict(row._mapping)
            _iso(d, "created_at")
            _iso(d, "updated_at")
            out.append(d)
        return out


def update_session(
    engine: Engine,
    session_id: int,
    user_id: int,
    *,
    title: Optional[str] = None,
    pinned: Optional[bool] = None,
    archived: Optional[bool] = None,
) -> bool:
    fields = {}
    if title    is not None: fields["title"]    = title
    if pinned   is not None: fields["pinned"]   = bool(pinned)
    if archived is not None: fields["archived"] = bool(archived)
    if not fields:
        return False
    fields["updated_at"] = _now()
    with engine.begin() as conn:
        result = conn.execute(
            chat_sessions_table.update()
            .where(chat_sessions_table.c.id == int(session_id))
            .where(chat_sessions_table.c.user_id == int(user_id))
            .values(**fields)
        )
        return result.rowcount > 0


def delete_session(engine: Engine, session_id: int, user_id: int) -> int:
    """Delete a session and its messages. Returns rows deleted (0 or 1)."""
    with engine.begin() as conn:
        conn.execute(
            chat_messages_table.delete()
            .where(chat_messages_table.c.session_id == int(session_id))
        )
        result = conn.execute(
            chat_sessions_table.delete()
            .where(chat_sessions_table.c.id == int(session_id))
            .where(chat_sessions_table.c.user_id == int(user_id))
        )
        return int(result.rowcount or 0)


def count_sessions(engine: Engine, user_id: int) -> int:
    with engine.connect() as conn:
        from sqlalchemy import select, func
        stmt = select(func.count()).select_from(chat_sessions_table).where(
            chat_sessions_table.c.user_id == int(user_id)
        )
        return int(conn.execute(stmt).scalar() or 0)


# ---------------------------------------------------------------------------
# Messages CRUD
# ---------------------------------------------------------------------------
def add_message(
    engine: Engine,
    session_id: int,
    role: str,
    content: str,
    sources_json: Optional[str] = None,
    feedback: Optional[str] = None,
    tokens: Optional[int] = None,
) -> int:
    """Append a message to a session and bump the session's counters."""
    with engine.begin() as conn:
        result = conn.execute(
            chat_messages_table.insert().values(
                session_id=int(session_id),
                role=role,
                content=content,
                sources_json=sources_json,
                feedback=feedback,
                tokens=tokens,
                created_at=_now(),
            )
        )
        new_id = int(result.inserted_primary_key[0])

        # Bump session counters and updated_at; update title/preview on
        # the first user message.
        sess = conn.execute(
            chat_sessions_table.select()
            .where(chat_sessions_table.c.id == int(session_id))
        ).fetchone()
        if sess:
            d = dict(sess._mapping)
            new_count = int(d.get("message_count") or 0) + 1
            update = {
                "message_count": new_count,
                "updated_at":    _now(),
            }
            if role == "user" and not d.get("preview"):
                update["preview"] = (content or "")[:240]
                if d.get("title") in (None, "", "New chat"):
                    update["title"] = _auto_title(content)
            conn.execute(
                chat_sessions_table.update()
                .where(chat_sessions_table.c.id == int(session_id))
                .values(**update)
            )
        return new_id


def list_messages(
    engine: Engine,
    session_id: int,
    user_id: int,
    limit: int = 500,
    offset: int = 0,
) -> List[Dict[str, Any]]:
    with engine.connect() as conn:
        # Make sure the session belongs to the user (security).
        owner = conn.execute(
            chat_sessions_table.select()
            .where(chat_sessions_table.c.id == int(session_id))
            .where(chat_sessions_table.c.user_id == int(user_id))
        ).fetchone()
        if not owner:
            return []

        stmt = (
            chat_messages_table.select()
            .where(chat_messages_table.c.session_id == int(session_id))
            .order_by(chat_messages_table.c.created_at.asc())
            .limit(limit).offset(offset)
        )
        out = []
        for r in conn.execute(stmt).fetchall():
            d = dict(r._mapping)
            _iso(d, "created_at")
            try:
                import json as _json
                d["sources"] = _json.loads(d.pop("sources_json") or "[]")
            except Exception:  # noqa: BLE001
                d["sources"] = []
            out.append(d)
        return out


def count_messages(engine: Engine, session_id: int) -> int:
    with engine.connect() as conn:
        from sqlalchemy import select, func
        stmt = select(func.count()).select_from(chat_messages_table).where(
            chat_messages_table.c.session_id == int(session_id)
        )
        return int(conn.execute(stmt).scalar() or 0)


def set_message_feedback(
    engine: Engine,
    message_id: int,
    user_id: int,
    feedback: str,
) -> bool:
    """Mark a message as liked/disliked — but only if the message belongs to
    one of the user's sessions (security check)."""
    with engine.begin() as conn:
        # Verify ownership.
        owned = conn.execute(
            chat_messages_table.select()
            .where(chat_messages_table.c.id == int(message_id))
        ).fetchone()
        if not owned:
            return False
        sess = conn.execute(
            chat_sessions_table.select()
            .where(chat_sessions_table.c.id == int(owned._mapping["session_id"]))
            .where(chat_sessions_table.c.user_id == int(user_id))
        ).fetchone()
        if not sess:
            return False
        conn.execute(
            chat_messages_table.update()
            .where(chat_messages_table.c.id == int(message_id))
            .values(feedback=feedback)
        )
        return True


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _iso(d: Dict[str, Any], key: str) -> None:
    if d.get(key) is not None:
        try:
            d[key] = d[key].isoformat()
        except Exception:  # noqa: BLE001
            d[key] = str(d[key])


def _auto_title(content: str, max_words: int = 8) -> str:
    """Derive a chat title from the first user message."""
    words = (content or "").strip().split()
    title = " ".join(words[:max_words])
    if len(words) > max_words:
        title += "…"
    return title[:255] or "New chat"


def group_by_recency(sessions: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    """
    Group a list of chat sessions into ChatGPT-style buckets:
        Pinned · Today · Yesterday · Previous 7 days · Older
    """
    from datetime import datetime, timezone, timedelta
    now = datetime.now(timezone.utc)
    today_start      = now.replace(hour=0, minute=0, second=0, microsecond=0)
    yesterday_start  = today_start - timedelta(days=1)
    week_start       = today_start - timedelta(days=7)

    pinned: List[Dict[str, Any]] = []
    today:  List[Dict[str, Any]] = []
    yesterday: List[Dict[str, Any]] = []
    prev7:  List[Dict[str, Any]] = []
    older:  List[Dict[str, Any]] = []

    for s in sessions:
        ts = _parse_iso(s.get("updated_at"))
        # Normalise naive datetimes to UTC (SQLite returns naive by default).
        if ts is not None and ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        if s.get("pinned"):
            pinned.append(s)
            continue
        if ts is None:
            older.append(s)
        elif ts >= today_start:
            today.append(s)
        elif ts >= yesterday_start:
            yesterday.append(s)
        elif ts >= week_start:
            prev7.append(s)
        else:
            older.append(s)

    return {
        "Pinned":           pinned,
        "Today":            today,
        "Yesterday":        yesterday,
        "Previous 7 days":  prev7,
        "Older":            older,
    }


def _parse_iso(s):
    if not s:
        return None
    try:
        # Handle trailing 'Z' from some serializers.
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except Exception:  # noqa: BLE001
        return None
