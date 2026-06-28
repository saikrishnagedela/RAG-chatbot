"""
REVIEWS + SENTIMENT (v3.0.0 — Phase 7)
========================================
Aggregates critic and audience reviews for a title.

In production you'd call out to:
    - OMDb API (IMDb ratings)
    - Rotten Tomatoes (partner API, paid)
    - JustWatch (free, no key)

For this demo we generate plausible mock data deterministically from the
title's show_id so the UI always has something to render, and we run a
lightweight rule-based sentiment scorer over the review text.

Backwards compatible:
    - Endpoint is additive (/reviews/<id>); old endpoints still work.
"""

from __future__ import annotations

import hashlib
import logging
import os
import re
from typing import Any, Dict, List, Tuple

import requests


log = logging.getLogger("netflix-rag.reviews")


# ---------------------------------------------------------------------------
# 1. Sentiment lexicon (very small but useful)
# ---------------------------------------------------------------------------
POSITIVE = {
    "great", "amazing", "excellent", "fantastic", "wonderful", "love",
    "loved", "perfect", "best", "brilliant", "masterpiece", "incredible",
    "awesome", "enjoyed", "engaging", "captivating", "memorable", "fun",
    "must-see", "must see", "highly", "recommend", "recommended",
    "heartwarming", "thrilling", "moving", "touching", "riveting",
}
NEGATIVE = {
    "bad", "boring", "worst", "terrible", "awful", "hate", "hated",
    "waste", "wasted", "poor", "disappointing", "disappointed",
    "slow", "predictable", "weak", "flat", "forgettable", "mediocre",
    "tedious", "unnecessary", "contrived", "overrated", "underwhelming",
    "horrible", "painful", "annoying", "dull",
}


def sentiment_score(text: str) -> Tuple[float, List[str]]:
    """
    Returns (polarity in [-1, 1], list of matched words).
    Polarity = (positive - negative) / max(1, total).
    """
    if not text:
        return 0.0, []
    tokens = re.findall(r"[A-Za-z][A-Za-z\-]+", text.lower())
    pos = [t for t in tokens if t in POSITIVE or any(p in t for p in POSITIVE)]
    neg = [t for t in tokens if t in NEGATIVE or any(n in t for n in NEGATIVE)]
    total = len(pos) + len(neg)
    if total == 0:
        return 0.0, []
    return (len(pos) - len(neg)) / total, pos + neg


def summarise_sentiment(reviews: List[str]) -> Dict[str, Any]:
    """Return positive / neutral / negative buckets + average polarity."""
    if not reviews:
        return {"positive": 0, "neutral": 0, "negative": 0,
                "average_polarity": 0.0, "total": 0}
    pos = neu = neg = 0
    polarities = []
    for r in reviews:
        score, _ = sentiment_score(r)
        polarities.append(score)
        if score >= 0.2: pos += 1
        elif score <= -0.2: neg += 1
        else: neu += 1
    return {
        "positive": pos,
        "neutral":  neu,
        "negative": neg,
        "average_polarity": round(sum(polarities) / len(polarities), 3),
        "total": len(reviews),
    }


# ---------------------------------------------------------------------------
# 2. Mock IMDb / Rotten Tomatoes data generator
# ---------------------------------------------------------------------------
def _seeded_int(seed: str, lo: int, hi: int) -> int:
    """Deterministic integer in [lo, hi] derived from `seed`."""
    h = int(hashlib.md5(seed.encode("utf-8")).hexdigest(), 16)
    return lo + (h % (hi - lo + 1))


def _seeded_pick(seed: str, items: List[str]) -> str:
    return items[_seeded_int(seed, 0, len(items) - 1)]


def _mock_review(seed: str, polarity: float) -> str:
    """Generate a plausible review with controlled sentiment."""
    pos_text = [
        "An absolute masterpiece — beautifully acted and genuinely moving. Highly recommended.",
        "Brilliant storytelling from start to finish. The performances are captivating.",
        "A wonderful, heartwarming story that keeps you engaged the whole way through.",
        "Loved every minute of it. Smart, stylish and unforgettable.",
    ]
    neg_text = [
        "Slow, predictable and ultimately forgettable. A waste of a great premise.",
        "Disappointing — the plot feels contrived and the characters are flat.",
        "Tedious and uninspired. I struggled to finish it.",
        "Overrated and underwhelming. Not worth the hype at all.",
    ]
    if polarity >= 0.2:
        return _seeded_pick(seed + ":p", pos_text)
    if polarity <= -0.2:
        return _seeded_pick(seed + ":n", neg_text)
    return _seeded_pick(seed + ":x", [
        "Mixed feelings about this one. Some great moments, some weaker ones.",
        "Decent enough but nothing memorable. Worth a single watch.",
    ])


def generate_reviews(show_id: str, title: str, count: int = 8) -> Dict[str, Any]:
    """
    Return a deterministic mock review bundle for a title.

    Includes both critic-style and audience-style reviews, with the
    distribution of positive / negative tuned by the show_id hash.
    """
    # Base sentiment — some titles are loved, some panned.
    base = (_seeded_int(show_id, 35, 95)) / 100.0   # critic score 35-95
    aud  = (_seeded_int(show_id + ":aud", 40, 95)) / 100.0

    critic_reviews = []
    audience_reviews = []
    for i in range(count):
        # Each individual review's polarity scatters around the base.
        crit_pol = base - 0.5 + (_seeded_int(f"{show_id}:c{i}", 0, 100) - 50) / 200.0
        aud_pol  = aud  - 0.5 + (_seeded_int(f"{show_id}:a{i}", 0, 100) - 50) / 200.0
        critic_reviews.append({
            "reviewer": _seeded_pick(f"{show_id}:cr{i}", [
                "The Daily Reel", "CinemaScope", "Reel Talk", "The Frame",
                "Silver Screen", "Popcorn & Policy",
            ]),
            "score":    max(0, min(100, round((base + (_seeded_int(f"{show_id}:cs{i}", -15, 15))) * 10) / 10)),
            "text":     _mock_review(f"{show_id}:c{i}", crit_pol),
            "date":     f"2026-{1 + (_seeded_int(f'{show_id}:m{i}', 0, 5)):02d}-{1 + (_seeded_int(f'{show_id}:d{i}', 0, 27)):02d}",
        })
        audience_reviews.append({
            "user":     f"viewer_{_seeded_int(f'{show_id}:u{i}', 1000, 9999)}",
            "score":    max(0, min(100, round((aud + (_seeded_int(f'{show_id}:as{i}', -20, 20))) * 10) / 10)),
            "text":     _mock_review(f"{show_id}:a{i}", aud_pol),
            "helpful_count": _seeded_int(f"{show_id}:h{i}", 0, 250),
        })

    crit_summary = summarise_sentiment([r["text"] for r in critic_reviews])
    aud_summary  = summarise_sentiment([r["text"] for r in audience_reviews])

    return {
        "show_id":       show_id,
        "title":         title,
        "imdb": {
            "rating":    round(base * 10, 1),         # x/10
            "votes":     _seeded_int(show_id + ":v", 1_000, 250_000),
            "metascore": round(base * 100),            # x/100
            "critic_summary": crit_summary,
            "critic_reviews":  critic_reviews,
        },
        "rotten_tomatoes": {
            "tomatometer":  int(base * 100),
            "audience_score": int(aud * 100),
            "critic_consensus": (
                "Critics largely agree that " + title + " delivers a memorable experience."
                if base >= 0.6 else
                "Reviews are mixed — some praise the ambition, others call it uneven."
            ),
            "audience_summary": aud_summary,
            "audience_reviews":  audience_reviews,
        },
        "overall_sentiment": {
            "score":        round((crit_summary["average_polarity"] + aud_summary["average_polarity"]) / 2, 3),
            "verdict":      "Positive" if base >= 0.65 else "Mixed" if base >= 0.45 else "Negative",
        },
    }


# ---------------------------------------------------------------------------
# 3. Live OMDb lookup (optional — only if OMDB_API_KEY set)
# ---------------------------------------------------------------------------
def fetch_omdb_ratings(title: str, year: Optional[int]) -> Dict[str, Any]:
    """Call OMDb for real IMDb / RT ratings. Returns {} if no key / error."""
    key = os.getenv("OMDB_API_KEY", "").strip()
    if not key:
        return {}
    try:
        params = {"apikey": key, "t": title}
        if year:
            params["y"] = str(year)
        r = requests.get("http://www.omdbapi.com/", params=params, timeout=4)
        data = r.json()
        if data.get("Response") != "True":
            return {}
        ratings = {x["Source"]: x["Value"] for x in data.get("Ratings", [])}
        return {
            "imdb_rating": data.get("imdbRating"),
            "imdb_votes":  data.get("imdbVotes"),
            "metascore":   data.get("Metascore"),
            "ratings":     ratings,
        }
    except Exception as exc:  # noqa: BLE001
        log.debug("OMDb lookup failed for %s: %s", title, exc)
        return {}
