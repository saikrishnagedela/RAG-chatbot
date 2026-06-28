"""
PHASE 5: DOCUMENT CREATION
===========================
Objective: Convert each row in the cleaned dataset into a structured
text document suitable for embedding and retrieval.

The resulting documents have the form:

    Title: ...
    Type: ...
    Director: ...
    Cast: ...
    Country: ...
    Release Year: ...
    Date Added: ...
    Rating: ...
    Duration: ...
    Genres: ...
    Description: ...
"""

from __future__ import annotations

from pathlib import Path
from typing import List, Dict, Any

import pandas as pd


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "dataset"
CLEAN_CSV = DATA_DIR / "netflix_cleaned.csv"
DOCUMENTS_FILE = ROOT / "embeddings" / "documents.pkl"


def _safe(value: Any) -> str:
    """Return a clean string version of a value, defaulting to 'N/A'."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return "N/A"
    return str(value).strip() or "N/A"


def row_to_document(row: pd.Series) -> Dict[str, Any]:
    """Build a structured document from a cleaned-data row."""
    doc_text = (
        f"Title: {_safe(row.get('title'))}\n"
        f"Type: {_safe(row.get('type'))}\n"
        f"Director: {_safe(row.get('director'))}\n"
        f"Cast: {_safe(row.get('cast'))}\n"
        f"Country: {_safe(row.get('country'))}\n"
        f"Release Year: {_safe(row.get('release_year'))}\n"
        f"Date Added: {_safe(row.get('date_added'))}\n"
        f"Rating: {_safe(row.get('rating'))}\n"
        f"Duration: {_safe(row.get('duration'))}\n"
        f"Genres: {_safe(row.get('listed_in'))}\n"
        f"Description: {_safe(row.get('description'))}\n"
    )
    return {
        "show_id": _safe(row.get("show_id")),
        "title": _safe(row.get("title")),
        "type": _safe(row.get("type")),
        "text": doc_text,
    }


def build_documents(csv_path: Path = CLEAN_CSV) -> List[Dict[str, Any]]:
    """Convert every row in the cleaned CSV to a structured document."""
    print("=" * 70)
    print("PHASE 5 - DOCUMENT CREATION")
    print("=" * 70)

    df = pd.read_csv(csv_path)
    documents: List[Dict[str, Any]] = [row_to_document(r) for _, r in df.iterrows()]

    print(f"[OK] Created {len(documents):,} documents.")

    # Print the first document as a sanity check.
    print("\n--- Example document (index 0) ---")
    print(documents[0]["text"])

    DOCUMENTS_FILE.parent.mkdir(parents=True, exist_ok=True)
    pd.to_pickle(documents, DOCUMENTS_FILE)
    print(f"\n[OK] Documents saved to: {DOCUMENTS_FILE}")

    print("\n" + "=" * 70)
    print("[DONE] Phase 5 complete.")
    print("=" * 70)
    return documents


if __name__ == "__main__":
    build_documents()
