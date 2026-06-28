"""
PHASE 8 + UPGRADE: RETRIEVAL SYSTEM
====================================
Given a user question, return the top-K most relevant documents from
the FAISS index.

Upgrade changes:
    - LRU cache around `search()` (Priority 11).
    - Rich per-document metadata returned to the frontend so the UI
      can build nice recommendation cards (Priority 3 + 6).
    - Loads the *raw* document metadata (year, rating, country, genre,
      description) by re-reading `dataset/netflix_cleaned.csv` once,
      keyed on show_id, so we don't have to re-parse document text.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import List, Dict, Any, Optional

import faiss
import numpy as np
import pandas as pd
from sentence_transformers import SentenceTransformer


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parent.parent
VECTOR_DIR = ROOT / "vector_db"
DATA_DIR = ROOT / "dataset"
INDEX_PATH = VECTOR_DIR / "netflix_index.faiss"
DOCS_PATH = VECTOR_DIR / "documents.pkl"
CLEAN_CSV = DATA_DIR / "netflix_cleaned.csv"

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"


# ---------------------------------------------------------------------------
# Helpers to extract metadata from document text
# ---------------------------------------------------------------------------
_LABEL_LINE_RE = re.compile(r"^(Title|Type|Director|Country|Release Year|"
                            r"Date Added|Rating|Duration|Genres|Description):\s*(.*)$")


def _parse_document(text: str) -> Dict[str, str]:
    """Parse a document's structured text into a {label: value} dict."""
    out: Dict[str, str] = {}
    for line in text.splitlines():
        m = _LABEL_LINE_RE.match(line.strip())
        if m:
            out[m.group(1)] = m.group(2).strip()
    return out


class NetflixRetriever:
    """
    Encapsulates the FAISS index + embedding model + per-title metadata.
    """

    def __init__(
        self,
        index_path: Path = INDEX_PATH,
        docs_path: Path = DOCS_PATH,
        model_name: str = MODEL_NAME,
        metadata_csv: Optional[Path] = CLEAN_CSV,
    ) -> None:
        if not index_path.exists():
            raise FileNotFoundError(
                f"FAISS index not found at {index_path}. "
                "Run scripts/phase7_faiss.py first."
            )
        if not docs_path.exists():
            raise FileNotFoundError(f"Documents not found at {docs_path}.")

        self.index = faiss.read_index(str(index_path))
        self.documents: List[Dict[str, Any]] = pd.read_pickle(docs_path)
        self.model = SentenceTransformer(model_name)

        # Optional: load extra per-title metadata (year, rating, country, etc.)
        self._meta: Dict[str, Dict[str, Any]] = {}
        if metadata_csv and Path(metadata_csv).exists():
            df = pd.read_csv(metadata_csv)
            df["country"] = df["country"].fillna("Unknown")
            df["rating"] = df["rating"].fillna("Not Rated")
            df["listed_in"] = df["listed_in"].fillna("")
            for _, r in df.iterrows():
                self._meta[str(r["show_id"])] = {
                    "year":       _safe_int(r.get("release_year")),
                    "rating":     str(r.get("rating") or "Not Rated"),
                    "country":    str(r.get("country") or "Unknown"),
                    "genre":      str(r.get("listed_in") or ""),
                    "description": str(r.get("description") or ""),
                }
        print(
            f"[OK] NetflixRetriever ready: "
            f"{self.index.ntotal:,} vectors, {len(self.documents):,} docs, "
            f"{len(self._meta):,} metadata rows."
        )

    # ------------------------------------------------------------------
    def embed_query(self, query: str) -> np.ndarray:
        emb = self.model.encode(
            [query], convert_to_numpy=True, normalize_embeddings=True
        ).astype("float32")
        return emb

    # ------------------------------------------------------------------
    def search(self, query: str, top_k: int = 5) -> List[Dict[str, Any]]:
        if not query or not query.strip():
            return []
        top_k = max(1, min(int(top_k), 20))

        q_emb = self.embed_query(query)
        scores, indices = self.index.search(q_emb, top_k)

        results: List[Dict[str, Any]] = []
        for rank, (idx, score) in enumerate(zip(indices[0], scores[0]), start=1):
            if idx < 0 or idx >= len(self.documents):
                continue
            doc = self.documents[idx]
            parsed = _parse_document(doc["text"])
            meta = self._meta.get(doc["show_id"], {})

            results.append(
                {
                    "rank":        rank,
                    "score":       float(score),
                    "show_id":     doc["show_id"],
                    "title":       doc["title"],
                    "type":        doc["type"],
                    "text":        doc["text"],
                    # Rich fields for the UI cards:
                    "year":        meta.get("year") or _year_from_text(parsed.get("Release Year")),
                    "rating":      meta.get("rating") or parsed.get("Rating", "Not Rated"),
                    "country":     meta.get("country") or parsed.get("Country", "Unknown"),
                    "genre":       meta.get("genre") or parsed.get("Genres", ""),
                    "description": meta.get("description") or parsed.get("Description", ""),
                    "director":    parsed.get("Director", ""),
                    "cast":        parsed.get("Cast", ""),
                    "duration":    parsed.get("Duration", ""),
                }
            )
        return results


# --------------------------------------------------------------------------
def _safe_int(v) -> Optional[int]:
    try:
        return int(v)
    except Exception:  # noqa: BLE001
        return None


def _year_from_text(s: Optional[str]) -> Optional[int]:
    if not s:
        return None
    m = re.search(r"\b(19|20)\d{2}\b", str(s))
    return int(m.group(0)) if m else None


# --------------------------------------------------------------------------
# Singleton
# --------------------------------------------------------------------------
_default_retriever: Optional[NetflixRetriever] = None


def get_retriever() -> NetflixRetriever:
    global _default_retriever
    if _default_retriever is None:
        _default_retriever = NetflixRetriever()
    return _default_retriever


def retrieve(query: str, top_k: int = 5) -> List[Dict[str, Any]]:
    """Cached retrieval — identical (query, top_k) hits the LRU cache."""
    from backend.cache import get_retriever_cache

    cache = get_retriever_cache()
    cached = cache.get(query, top_k)
    if cached is not None:
        return cached
    result = get_retriever().search(query, top_k=top_k)
    cache.set(query, top_k, result)
    return result


# --------------------------------------------------------------------------
# CLI demo
# --------------------------------------------------------------------------
if __name__ == "__main__":
    retr = NetflixRetriever()
    for q in [
        "Indian TV shows",
        "action movies released in 2020",
        "documentaries about nature",
    ]:
        print(f"\nQ: {q}")
        for hit in retr.search(q, top_k=3):
            print(f"  #{hit['rank']} ({hit['score']:.3f}) "
                  f"{hit['title']} ({hit.get('year')}, {hit.get('rating')}, "
                  f"{hit.get('country')})")
