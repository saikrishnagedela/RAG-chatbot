"""
USER-FACING DATABASE LAYER (Upgrade — Priority 8)
=================================================
Defines the additional tables (chat_history, saved_recommendations,
analytics) and exposes small CRUD helpers used by the Flask API.

Keeps the same SQLAlchemy + SQLite/Postgres dual-backend pattern as
database/db_manager.py so the upgrade is fully backwards compatible.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, List, Dict, Any

from sqlalchemy import (
    Column,
    DateTime,
    Float,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    Index,
)

# SQLite's autoincrement only works on plain INTEGER PRIMARY KEY.
# BigInteger + autoincrement fails on SQLite. Use Integer universally so
# the same schema works on both SQLite and PostgreSQL.
_ID = Integer
from sqlalchemy.engine import Engine


# Re-use the engine factory and metadata from db_manager so the two
# layers share a single SQLAlchemy MetaData catalogue.
from database.db_manager import make_engine, metadata  # noqa: E402


# ---------------------------------------------------------------------------
# Schema definitions
# ---------------------------------------------------------------------------
chat_history_table = Table(
    "chat_history",
    metadata,
    Column("id",          Integer, primary_key=True, autoincrement=True),
    Column("session_id",  String,    nullable=False, index=True),
    Column("role",        String,    nullable=False),    # 'user' | 'bot'
    Column("content",     Text,      nullable=False),
    Column("sources_json", Text),                         # JSON array of sources
    Column("feedback",    String),                       # 'like' / 'dislike' / NULL
    Column("created_at",  DateTime(timezone=True),
           nullable=False,
           default=lambda: datetime.now(timezone.utc)),
    Index("idx_chat_session_time", "session_id", "created_at"),
)


saved_recommendations_table = Table(
    "saved_recommendations",
    metadata,
    Column("id",          Integer, primary_key=True, autoincrement=True),
    Column("session_id",  String,    nullable=False),
    Column("show_id",     String,    nullable=False),
    Column("title",       String,    nullable=False),
    Column("type",        String),
    Column("year",        Integer),
    Column("rating",      String),
    Column("country",     String),
    Column("genre",       String),
    Column("description", Text),
    Column("score",       Float),
    Column("created_at",  DateTime(timezone=True),
           nullable=False,
           default=lambda: datetime.now(timezone.utc)),
)


analytics_table = Table(
    "analytics",
    metadata,
    Column("id",         Integer, primary_key=True, autoincrement=True),
    Column("session_id", String),
    Column("event",      String,    nullable=False, index=True),
    Column("query",      Text),
    Column("metadata",   Text),                          # JSON blob
    Column("created_at", DateTime(timezone=True),
           nullable=False,
           default=lambda: datetime.now(timezone.utc)),
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def ensure_user_tables(engine: Engine) -> None:
    """Create user-facing tables if they don't already exist."""
    metadata.create_all(engine, tables=[
        chat_history_table,
        saved_recommendations_table,
        analytics_table,
    ])


def _now() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# chat_history CRUD
# ---------------------------------------------------------------------------
def insert_chat_message(
    engine: Engine,
    session_id: str,
    role: str,
    content: str,
    sources_json: Optional[str] = None,
    feedback: Optional[str] = None,
) -> int:
    """Insert a single chat row and return its new id."""
    with engine.begin() as conn:
        result = conn.execute(
            chat_history_table.insert().values(
                session_id=session_id,
                role=role,
                content=content,
                sources_json=sources_json,
                feedback=feedback,
                created_at=_now(),
            )
        )
        return int(result.inserted_primary_key[0])


def fetch_chat_history(
    engine: Engine,
    session_id: Optional[str] = None,
    limit: int = 200,
) -> List[Dict[str, Any]]:
    """Return chat history rows, optionally filtered by session."""
    import json as _json
    stmt = chat_history_table.select().order_by(
        chat_history_table.c.created_at.desc()
    ).limit(limit)
    if session_id:
        stmt = stmt.where(chat_history_table.c.session_id == session_id)
    rows = []
    with engine.connect() as conn:
        for r in conn.execute(stmt).fetchall():
            r = dict(r._mapping)
            try:
                r["sources"] = _json.loads(r.pop("sources_json") or "[]")
            except Exception:  # noqa: BLE001
                r["sources"] = []
            r["created_at"] = r["created_at"].isoformat() if r.get("created_at") else None
            rows.append(r)
    rows.reverse()              # chronological
    return rows


def set_chat_feedback(
    engine: Engine,
    message_id: int,
    feedback: str,
) -> bool:
    """Set feedback ('like' / 'dislike') on a specific chat row."""
    with engine.begin() as conn:
        result = conn.execute(
            chat_history_table.update()
            .where(chat_history_table.c.id == message_id)
            .values(feedback=feedback)
        )
        return result.rowcount > 0


def delete_chat_history(engine: Engine, session_id: Optional[str] = None) -> int:
    """Delete chat history (one session or all). Returns rows deleted."""
    with engine.begin() as conn:
        stmt = chat_history_table.delete()
        if session_id:
            stmt = stmt.where(chat_history_table.c.session_id == session_id)
        result = conn.execute(stmt)
        return int(result.rowcount or 0)


# ---------------------------------------------------------------------------
# saved_recommendations CRUD
# ---------------------------------------------------------------------------
def save_recommendation(
    engine: Engine,
    session_id: str,
    item: Dict[str, Any],
) -> int:
    """
    Persist a single recommendation (idempotent on (session, show_id)).

    `item` is expected to contain: show_id, title, type, year, rating,
    country, genre, description, score.
    """
    import json as _json
    with engine.begin() as conn:
        existing = conn.execute(
            saved_recommendations_table.select().where(
                (saved_recommendations_table.c.session_id == session_id)
                & (saved_recommendations_table.c.show_id == item["show_id"])
            )
        ).fetchone()
        if existing:
            return int(existing._mapping["id"])

        result = conn.execute(
            saved_recommendations_table.insert().values(
                session_id=session_id,
                show_id=item["show_id"],
                title=item.get("title", ""),
                type=item.get("type"),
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


def fetch_saved_recommendations(
    engine: Engine, session_id: str
) -> List[Dict[str, Any]]:
    with engine.connect() as conn:
        stmt = (
            saved_recommendations_table.select()
            .where(saved_recommendations_table.c.session_id == session_id)
            .order_by(saved_recommendations_table.c.created_at.desc())
        )
        rows = []
        for r in conn.execute(stmt).fetchall():
            r = dict(r._mapping)
            r["created_at"] = r["created_at"].isoformat() if r.get("created_at") else None
            rows.append(r)
        return rows


def delete_saved_recommendation(
    engine: Engine, session_id: str, show_id: str
) -> bool:
    with engine.begin() as conn:
        result = conn.execute(
            saved_recommendations_table.delete().where(
                (saved_recommendations_table.c.session_id == session_id)
                & (saved_recommendations_table.c.show_id == show_id)
            )
        )
        return result.rowcount > 0


# ---------------------------------------------------------------------------
# analytics CRUD
# ---------------------------------------------------------------------------
def log_event(
    engine: Engine,
    event: str,
    session_id: Optional[str] = None,
    query: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
) -> int:
    """Insert a single analytics row."""
    import json as _json
    with engine.begin() as conn:
        result = conn.execute(
            analytics_table.insert().values(
                session_id=session_id,
                event=event,
                query=query,
                metadata=_json.dumps(metadata) if metadata else None,
                created_at=_now(),
            )
        )
        return int(result.inserted_primary_key[0])


def fetch_analytics(
    engine: Engine, limit: int = 500
) -> List[Dict[str, Any]]:
    """Return recent analytics rows."""
    import json as _json
    with engine.connect() as conn:
        stmt = (
            analytics_table.select()
            .order_by(analytics_table.c.created_at.desc())
            .limit(limit)
        )
        rows = []
        for r in conn.execute(stmt).fetchall():
            r = dict(r._mapping)
            try:
                r["metadata_parsed"] = _json.loads(r.get("metadata") or "{}")
            except Exception:  # noqa: BLE001
                r["metadata_parsed"] = {}
            r["created_at"] = r["created_at"].isoformat() if r.get("created_at") else None
            rows.append(r)
        return rows


def fetch_analytics_summary(engine: Engine) -> Dict[str, Any]:
    """Aggregate counters for the dashboard."""
    import json as _json
    summary: Dict[str, Any] = {
        "total_events":      0,
        "total_chats":       0,
        "total_searches":    0,
        "total_saves":       0,
        "total_feedback":    0,
        "unique_sessions":   0,
        "top_queries":       [],
        "recent_activity":   [],
    }
    with engine.connect() as conn:
        # Total events
        summary["total_events"] = int(
            conn.execute(analytics_table.select().with_only_columns(
                analytics_table.c.id
            )).rowcount or 0
        )
        # Per-event counts
        for ev in ["chat", "search", "save", "feedback", "dashboard_view"]:
            n = conn.execute(
                analytics_table.select().where(analytics_table.c.event == ev)
            ).rowcount or 0
            summary[f"total_{ev}s" if ev.endswith("h") or ev.endswith("e") else f"total_{ev}s"] = n

        # Top queries (group by query text) — use raw SQL for the COUNT/GROUP BY.
        from sqlalchemy import text
        try:
            rows = conn.execute(
                text(
                    f"SELECT query, COUNT(*) AS c FROM {analytics_table.name} "
                    f"WHERE query IS NOT NULL AND event='chat' "
                    f"GROUP BY query ORDER BY c DESC LIMIT 5"
                )
            ).fetchall()
            summary["top_queries"] = [{"query": r[0], "count": int(r[1])} for r in rows]
        except Exception:  # noqa: BLE001
            summary["top_queries"] = []

        # Recent activity (last 10 events)
        recent = conn.execute(
            analytics_table.select()
            .order_by(analytics_table.c.created_at.desc())
            .limit(10)
        ).fetchall()
        for r in recent:
            d = dict(r._mapping)
            d["created_at"] = d["created_at"].isoformat() if d.get("created_at") else None
            summary["recent_activity"].append(d)

    # Compute display-friendly totals
    summary["total_chats"]     = summary.pop("total_chats", 0)
    summary["total_searches"]  = summary.pop("total_searches", 0)
    summary["total_saves"]     = summary.pop("total_saves", 0)
    summary["total_feedback"]  = summary.pop("total_feedbacks", 0)
    return summary


# ---------------------------------------------------------------------------
# Convenience: auto-init on import
# ---------------------------------------------------------------------------
_default_engine: Optional[Engine] = None


def get_engine() -> Engine:
    """Return the shared SQLAlchemy engine (lazy + cached)."""
    global _default_engine
    if _default_engine is None:
        _default_engine = make_engine()
        ensure_user_tables(_default_engine)
    return _default_engine
