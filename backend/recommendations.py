"""
RECOMMENDATION ENGINE (v3.0.0 — Phase 10)
===========================================
Two complementary strategies:

    1. Content-based  — already implemented via FAISS + Sentence-Transformers
       (this module just wraps it in a clean interface).

    2. Collaborative  — item-based co-occurrence over saved titles per user.

The hybrid ranker linearly combines both scores.

Backwards compatible:
    - The pre-existing /recommendations endpoint still works.
    - New /recommendations/hybrid and /recommendations/collaborative
      endpoints are additive.
"""

from __future__ import annotations

import logging
from collections import Counter
from typing import Any, Dict, List, Optional

from backend.search import get_retriever
from database import user_tables as user_db
from database import auth_tables as auth_db


log = logging.getLogger("netflix-rag.recommender")


# ---------------------------------------------------------------------------
# 1. Content-based (delegates to existing retriever)
# ---------------------------------------------------------------------------
def content_based(
    query: str, top_k: int = 8,
) -> List[Dict[str, Any]]:
    """Plain FAISS-based content recommendation."""
    return get_retriever().search(query, top_k=top_k)


# ---------------------------------------------------------------------------
# 2. Collaborative (item-item co-occurrence)
# ---------------------------------------------------------------------------
def collaborative_for_user(engine, user_id: int, top_k: int = 8) -> List[Dict[str, Any]]:
    """
    Item-based collaborative filtering:

        1. Look at every other user who has saved the same titles as me.
        2. Find titles they saved that I haven't.
        3. Rank by frequency × avg similarity to my saved set.
    """
    try:
        # My saved show_ids.
        my_saved = {row["show_id"] for row in user_db.fetch_saved_recommendations(engine, user_id)}
        my_fav   = {row["show_id"] for row in auth_db.list_favorites(engine, user_id)}
        my_seed  = my_saved | my_fav
        if not my_seed:
            return []
        # Pull every other user's saved set from the same table.
        with engine.connect() as conn:
            rows = conn.execute(user_db.saved_recommendations_table.select()).fetchall()
        # Build a map: show_id -> set of user_ids who saved it.
        co: Dict[str, set] = {}
        for r in rows:
            d = dict(r._mapping)
            co.setdefault(d["show_id"], set()).add(d["session_id"])
        # For each user that shares ≥1 save with me, count their other saves.
        scores: Counter = Counter()
        for show_id in my_seed:
            for other_user in co.get(show_id, set()):
                for other_show, other_users in co.items():
                    if other_user in other_users and other_show not in my_seed:
                        scores[other_show] += 1
        if not scores:
            return []
        # Resolve the show_ids back to full metadata.
        top = scores.most_common(top_k * 3)
        with engine.connect() as conn:
            from sqlalchemy import text
            ids = [sid for sid, _ in top]
            if not ids:
                return []
            placeholders = ",".join(f":id{i}" for i in range(len(ids)))
            q = text(
                f"SELECT show_id, title, type, release_year, rating, country, "
                f"listed_in, description FROM clean_data WHERE show_id IN ({placeholders})"
            )
            params = {f"id{i}": sid for i, sid in enumerate(ids)}
            res = conn.execute(q, params).fetchall()
        meta = {dict(r._mapping)["show_id"]: dict(r._mapping) for r in res}
        # Combine with co-occurrence score.
        out = []
        for sid, sc in top[:top_k]:
            m = meta.get(sid)
            if not m:
                continue
            out.append({
                "show_id":     m["show_id"],
                "title":       m["title"],
                "type":        m.get("type"),
                "year":        m.get("release_year"),
                "rating":      m.get("rating"),
                "country":     m.get("country"),
                "genre":       m.get("listed_in"),
                "description": (m.get("description") or "")[:280],
                "score":       float(sc) / max(1, len(my_seed)),
                "method":      "collaborative",
            })
        return out
    except Exception as exc:  # noqa: BLE001
        log.warning("collaborative_for_user failed: %s", exc)
        return []


# ---------------------------------------------------------------------------
# 3. Hybrid (content + collaborative)
# ---------------------------------------------------------------------------
def hybrid(
    engine, user_id: int, query: str = "Top picks across genres and countries",
    top_k: int = 8, content_weight: float = 0.7,
) -> List[Dict[str, Any]]:
    """
    Merge content-based and collaborative scores.

    Score = content_weight * cb_score + (1 - content_weight) * cf_score.
    """
    cb = {r["show_id"]: r for r in content_based(query, top_k=top_k * 2)}
    cf = {r["show_id"]: r for r in collaborative_for_user(engine, user_id, top_k=top_k * 2)}

    all_ids = set(cb) | set(cf)
    ranked = []
    for sid in all_ids:
        cb_r = cb.get(sid)
        cf_r = cf.get(sid)
        cb_score = float(cb_r["score"]) if cb_r else 0.0
        cf_score = float(cf_r["score"]) if cf_r else 0.0
        blended = content_weight * cb_score + (1 - content_weight) * cf_score
        merged = (cb_r or cf_r).copy()
        merged["score"]        = round(blended, 4)
        merged["cb_score"]     = round(cb_score, 4)
        merged["cf_score"]     = round(cf_score, 4)
        merged["method"]       = "hybrid"
        ranked.append(merged)
    ranked.sort(key=lambda r: r["score"], reverse=True)
    return ranked[:top_k]
