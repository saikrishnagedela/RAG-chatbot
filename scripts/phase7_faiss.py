"""
PHASE 7: FAISS VECTOR DATABASE
===============================
Objective: Build a FAISS index over the embeddings produced in Phase 6.

We use IndexFlatIP with L2-normalised embeddings, which is equivalent to
cosine similarity search and gives exact (non-approximate) results.

Outputs:
    vector_db/netflix_index.faiss   - the FAISS index
    vector_db/documents.pkl        - the documents aligned with index rows
"""

from __future__ import annotations

from pathlib import Path
from typing import List, Dict, Any

import numpy as np
import pandas as pd
import faiss


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parent.parent
EMBED_DIR = ROOT / "embeddings"
VECTOR_DIR = ROOT / "vector_db"

EMBEDDINGS_PATH = EMBED_DIR / "embeddings.npy"
DOCS_PATH = EMBED_DIR / "documents.pkl"
INDEX_PATH = VECTOR_DIR / "netflix_index.faiss"


def build_faiss_index(
    embeddings_path: Path = EMBEDDINGS_PATH,
    docs_path: Path = DOCS_PATH,
    index_path: Path = INDEX_PATH,
) -> faiss.Index:
    """Build and persist a FAISS index from pre-computed embeddings."""
    print("=" * 70)
    print("PHASE 7 - FAISS VECTOR DATABASE")
    print("=" * 70)

    if not embeddings_path.exists():
        raise FileNotFoundError(
            f"Embeddings not found: {embeddings_path}. Run phase6_embeddings.py first."
        )

    embeddings = np.load(embeddings_path)
    docs: List[Dict[str, Any]] = pd.read_pickle(docs_path)
    print(f"[INFO] Loaded {embeddings.shape[0]:,} embeddings (dim={embeddings.shape[1]})")
    print(f"[INFO] Loaded {len(docs):,} documents")

    dim = embeddings.shape[1]

    # IndexFlatIP = exact inner-product search.
    # With L2-normalised embeddings (set in Phase 6) this is cosine similarity.
    index = faiss.IndexFlatIP(dim)
    index.add(embeddings)
    print(f"[OK] FAISS index size: {index.ntotal:,} vectors")

    VECTOR_DIR.mkdir(parents=True, exist_ok=True)
    faiss.write_index(index, str(index_path))
    print(f"[OK] Index saved to: {index_path}")

    # Save documents next to the index so the retrieval pipeline can hydrate
    # results without depending on the embeddings folder.
    docs_out = VECTOR_DIR / "documents.pkl"
    pd.to_pickle(docs, docs_out)
    print(f"[OK] Documents saved to: {docs_out}")

    print("\n" + "=" * 70)
    print("[DONE] Phase 7 complete.")
    print("=" * 70)
    return index


if __name__ == "__main__":
    build_faiss_index()
