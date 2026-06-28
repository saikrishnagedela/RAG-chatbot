"""
PHASE 6: EMBEDDING GENERATION
==============================
Objective: Convert every document produced in Phase 5 into a 384-dim
embedding using the all-MiniLM-L6-v2 Sentence Transformer.

Embeddings are stored as float32 numpy arrays so they can be ingested
directly by FAISS in Phase 7.
"""

from __future__ import annotations

from pathlib import Path
from typing import List, Dict, Any

import numpy as np
import pandas as pd
from sentence_transformers import SentenceTransformer


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parent.parent
EMBED_DIR = ROOT / "embeddings"
DOCS_PATH = EMBED_DIR / "documents.pkl"
EMBEDDINGS_PATH = EMBED_DIR / "embeddings.npy"
META_PATH = EMBED_DIR / "documents_metadata.csv"

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
EMBEDDING_DIM = 384


def load_documents(path: Path = DOCS_PATH) -> List[Dict[str, Any]]:
    if not path.exists():
        raise FileNotFoundError(
            f"Documents file not found: {path}. Run phase5_documents.py first."
        )
    docs = pd.read_pickle(path)
    print(f"[INFO] Loaded {len(docs):,} documents from {path.name}")
    return docs


def generate_embeddings(
    documents: List[Dict[str, Any]],
    model_name: str = MODEL_NAME,
    batch_size: int = 64,
    show_progress: bool = True,
) -> np.ndarray:
    """Embed every document's text and return a float32 array."""
    print("=" * 70)
    print("PHASE 6 - EMBEDDING GENERATION")
    print("=" * 70)

    print(f"[INFO] Loading embedding model: {model_name}")
    model = SentenceTransformer(model_name)

    texts = [doc["text"] for doc in documents]
    print(f"[INFO] Encoding {len(texts):,} documents (dim={EMBEDDING_DIM})")

    embeddings = model.encode(
        texts,
        batch_size=batch_size,
        convert_to_numpy=True,
        show_progress_bar=show_progress,
        normalize_embeddings=True,   # cosine-sim friendly for FAISS IndexFlatIP
    )
    embeddings = embeddings.astype("float32")
    print(f"[OK] Embeddings shape: {embeddings.shape}, dtype: {embeddings.dtype}")

    EMBED_DIR.mkdir(parents=True, exist_ok=True)
    np.save(EMBEDDINGS_PATH, embeddings)
    print(f"[OK] Saved embeddings to: {EMBEDDINGS_PATH}")

    metadata = pd.DataFrame(
        [
            {
                "show_id": d["show_id"],
                "title": d["title"],
                "type": d["type"],
            }
            for d in documents
        ]
    )
    metadata.to_csv(META_PATH, index=False)
    print(f"[OK] Saved metadata to:  {META_PATH}")

    print("\n" + "=" * 70)
    print("[DONE] Phase 6 complete.")
    print("=" * 70)
    return embeddings


if __name__ == "__main__":
    docs = load_documents()
    generate_embeddings(docs)
