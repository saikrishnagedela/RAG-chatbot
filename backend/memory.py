"""
CHAT SESSION MEMORY (Upgrade — Priority 5)
===========================================
Stores per-session conversation context so follow-up questions
("which one is best?", "more like that", "in 2020 instead?") understand
what has already been discussed.

Design choices:
    - In-process dict keyed by session_id (no Redis dependency).
    - Bounded (last N turns) so memory doesn't grow unbounded.
    - Optional persistence to PostgreSQL via database.user_tables.

Public API:
    SessionMemory(session_id)        - one per browser session
        .add_user(question)
        .add_bot(answer, sources, recommendations)
        .context_for_llm()           - formatted string for the prompt
        .recent_recommendations()    - titles from the last N bot turns
        .last_question()             - last user question
"""

from __future__ import annotations

import time
import threading
from collections import deque
from dataclasses import dataclass, field
from typing import Deque, Dict, List, Optional, Any


DEFAULT_MAX_TURNS = 6          # 6 user-assistant pairs ≈ ~12 messages
DEFAULT_TTL_SECONDS = 60 * 60   # 1 hour idle -> drop session


# ---------------------------------------------------------------------------
@dataclass
class Turn:
    role: str                   # "user" | "assistant"
    content: str
    sources: List[Dict[str, Any]] = field(default_factory=list)
    recommendations: List[str] = field(default_factory=list)
    timestamp: float = field(default_factory=lambda: time.time())


# ---------------------------------------------------------------------------
class SessionMemory:
    """Bounded per-session memory of user/bot turns."""

    def __init__(self, session_id: str, max_turns: int = DEFAULT_MAX_TURNS):
        self.session_id = session_id
        self.max_turns = max_turns
        self._turns: Deque[Turn] = deque(maxlen=max_turns * 2)
        self._last_touched = time.time()

    # ------------------------------------------------------------------
    # Mutators
    # ------------------------------------------------------------------
    def add_user(self, question: str) -> None:
        self._touch()
        self._turns.append(Turn(role="user", content=question.strip()))

    def add_bot(
        self,
        answer: str,
        sources: Optional[List[Dict[str, Any]]] = None,
        recommendations: Optional[List[str]] = None,
    ) -> None:
        self._touch()
        recs = list(recommendations or [])
        if not recs and sources:
            # Auto-derive recommendations from titles in the sources.
            recs = [s.get("title", "") for s in sources if s.get("title")][:5]
        self._turns.append(
            Turn(
                role="assistant",
                content=answer,
                sources=sources or [],
                recommendations=recs,
            )
        )

    def clear(self) -> None:
        self._turns.clear()
        self._last_touched = time.time()

    # ------------------------------------------------------------------
    # Readers
    # ------------------------------------------------------------------
    def turns(self) -> List[Turn]:
        return list(self._turns)

    def last_user_question(self) -> Optional[str]:
        for t in reversed(self._turns):
            if t.role == "user":
                return t.content
        return None

    def last_question(self) -> Optional[str]:
        return self.last_user_question()

    def recent_recommendations(self, n: int = 10) -> List[str]:
        seen, out = set(), []
        for t in reversed(self._turns):
            for r in t.recommendations:
                if r and r not in seen:
                    seen.add(r)
                    out.append(r)
                    if len(out) >= n:
                        return out
        return out

    def recent_sources(self, n: int = 10) -> List[Dict[str, Any]]:
        seen, out = set(), []
        for t in reversed(self._turns):
            for s in t.sources:
                key = s.get("show_id") or s.get("title")
                if key and key not in seen:
                    seen.add(key)
                    out.append(s)
                    if len(out) >= n:
                        return out
        return out

    def context_for_llm(self, max_chars: int = 1500) -> str:
        """Return a compact text block summarising prior context."""
        if not self._turns:
            return ""
        lines = ["CONVERSATION SO FAR (for context only):"]
        budget = max_chars
        for t in list(self._turns)[-6:]:
            prefix = "User" if t.role == "user" else "Assistant"
            line = f"- {prefix}: {t.content[:200]}"
            if t.recommendations and t.role == "assistant":
                line += f"  [Recommended: {', '.join(t.recommendations[:3])}]"
            if len(line) > budget:
                break
            lines.append(line)
            budget -= len(line)
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------
    def _touch(self) -> None:
        self._last_touched = time.time()

    def is_expired(self, ttl: int = DEFAULT_TTL_SECONDS) -> bool:
        return (time.time() - self._last_touched) > ttl


# ---------------------------------------------------------------------------
# In-process registry of session memories
# ---------------------------------------------------------------------------
_lock = threading.Lock()
_memories: Dict[str, SessionMemory] = {}


def get_memory(session_id: str) -> SessionMemory:
    """Get-or-create the memory for a given session id."""
    with _lock:
        mem = _memories.get(session_id)
        if mem is None or mem.is_expired():
            mem = SessionMemory(session_id)
            _memories[session_id] = mem
        else:
            mem._touch()
        return mem


def clear_memory(session_id: str) -> bool:
    with _lock:
        mem = _memories.get(session_id)
        if mem is None:
            return False
        mem.clear()
        return True


def forget_session(session_id: str) -> None:
    with _lock:
        _memories.pop(session_id, None)


def gc(ttl: int = DEFAULT_TTL_SECONDS) -> int:
    """Drop expired sessions.  Returns the count purged."""
    purged = 0
    with _lock:
        for sid in list(_memories.keys()):
            if _memories[sid].is_expired(ttl):
                _memories.pop(sid, None)
                purged += 1
    return purged


def active_session_count() -> int:
    with _lock:
        return len(_memories)
