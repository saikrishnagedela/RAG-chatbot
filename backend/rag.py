"""
PHASE 9 + UPGRADE: RAG PIPELINE
================================
End-to-end Retrieval-Augmented Generation pipeline.

Upgrade changes:
    - Per-session memory integration (Priority 5).
    - Rich source objects returned (title, year, rating, country, genre,
      description) so the frontend can render Netflix-style cards
      (Priority 3 + 6).
    - Conversation context prepended to the LLM prompt so follow-ups
      like "which one is best?" resolve to the previous list.

Workflow:

    User Question
        ↓
    Embedding (Sentence-Transformers)
        ↓
    FAISS Search
        ↓
    Retrieve Context (top-K documents)
        ↓
    Build LLM Prompt (+ conversation memory)
        ↓
    LLM generates answer
        ↓
    Return answer + rich sources
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import List, Dict, Any, Optional

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from backend.search import get_retriever        # noqa: E402
from backend.llm import get_llm, generate_answer # noqa: E402
from backend.memory import get_memory           # noqa: E402


DEFAULT_TOP_K = 5


# ---------------------------------------------------------------------------
def _format_context(documents: List[Dict[str, Any]]) -> List[str]:
    """Pass the documents' full text to the LLM as context."""
    return [d["text"] for d in documents]


def _summarise_sources(documents: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Compact source objects for the frontend (Netflix-style cards)."""
    out = []
    for d in documents:
        genres = d.get("genre") or ""
        if isinstance(genres, str) and ", " in genres:
            primary_genre = genres.split(", ")[0]
        else:
            primary_genre = genres or "—"

        out.append(
            {
                "rank":        d["rank"],
                "title":       d["title"],
                "type":        d["type"],
                "score":       round(d["score"], 4),
                "show_id":     d["show_id"],
                "year":        d.get("year"),
                "rating":      d.get("rating"),
                "country":     d.get("country"),
                "genre":       genres,
                "primary_genre": primary_genre,
                "description": (d.get("description") or "")[:280],
                "director":    d.get("director"),
                "duration":    d.get("duration"),
            }
        )
    return out


# ---------------------------------------------------------------------------
def answer_question(
    question: str,
    top_k: int = DEFAULT_TOP_K,
    llm: Optional[Any] = None,
    session_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Full RAG flow: retrieve → prompt → generate → return.
    """
    if not question or not question.strip():
        return {
            "question":      question,
            "answer":        "Please ask me a question about Netflix titles.",
            "sources":       [],
            "num_retrieved": 0,
            "session_id":    session_id,
        }

    retriever = get_retriever()
    retrieved = retriever.search(question, top_k=top_k)
    context_blocks = _format_context(retrieved)

    # Look up conversation memory if a session id was provided.
    memory = get_memory(session_id) if session_id else None
    conv_context = memory.context_for_llm() if memory else ""

    if not context_blocks:
        return {
            "question":      question,
            "answer":        "I couldn't find anything relevant in the catalogue.",
            "sources":       [],
            "num_retrieved": 0,
            "session_id":    session_id,
        }

    answer = generate_answer(
        question=question,
        context_blocks=context_blocks,
        llm=llm or get_llm(),
        conversation_context=conv_context,
    )

    # Update memory (best-effort).
    if memory is not None:
        try:
            memory.add_user(question)
            memory.add_bot(
                answer=answer,
                sources=_summarise_sources(retrieved),
                recommendations=[s["title"] for s in retrieved],
            )
        except Exception:  # noqa: BLE001
            pass

    return {
        "question":      question,
        "answer":        answer,
        "sources":       _summarise_sources(retrieved),
        "num_retrieved": len(retrieved),
        "session_id":    session_id,
    }


# ---------------------------------------------------------------------------
# CLI demo
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    sample_questions = [
        "Recommend Indian TV shows.",
        "Show me action movies released in 2020.",
        "What are good documentaries about nature?",
        "Suggest Korean dramas released after 2018.",
        "Which one is best?",                       # follow-up, uses memory
    ]
    sess = "demo-session"
    for q in sample_questions:
        print(f"\n{'=' * 60}\nQ: {q}\n{'=' * 60}")
        result = answer_question(q, session_id=sess)
        print(f"A: {result['answer']}\n")
        print("Sources:")
        for s in result["sources"]:
            print(f"  - {s['title']} ({s['year']}, {s['rating']}, {s['country']})")
