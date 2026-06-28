"""
Master pipeline runner.

Executes every phase in sequence:

    1. Data loading & inspection
    2. Data cleaning -> netflix_cleaned.csv
    3. EDA charts
    4. PostgreSQL (or SQLite) loading
    5. Document creation
    6. Embedding generation
    7. FAISS index
    8. Retrieval smoke test
    9. RAG end-to-end smoke test

Usage:
    python scripts/run_pipeline.py            # run everything
    python scripts/run_pipeline.py --skip-db   # skip the database phase
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def banner(text: str, char: str = "=") -> None:
    print()
    print(char * 70)
    print(text)
    print(char * 70)


def main(skip_db: bool = False) -> None:
    started = time.time()

    # ------------------------------------------------------------------
    # 1. Data loading & inspection
    # ------------------------------------------------------------------
    banner("[1/9] PHASE 1 - DATA LOADING")
    from scripts.phase1_data_loading import load_dataset, inspect_dataset
    df = load_dataset()
    inspect_dataset(df)

    # ------------------------------------------------------------------
    # 2. Data cleaning
    # ------------------------------------------------------------------
    banner("[2/9] PHASE 2 - DATA CLEANING")
    from scripts.phase2_data_cleaning import load_raw, clean_pipeline
    df_raw = load_raw()
    df_clean = clean_pipeline(df_raw)

    # ------------------------------------------------------------------
    # 3. EDA
    # ------------------------------------------------------------------
    banner("[3/9] PHASE 3 - EXPLORATORY DATA ANALYSIS")
    from scripts.phase3_eda import run_eda
    run_eda()

    # ------------------------------------------------------------------
    # 4. PostgreSQL / SQL database
    # ------------------------------------------------------------------
    if not skip_db:
        banner("[4/9] PHASE 4 - POSTGRESQL DATABASE")
        from database.db_manager import load_to_database, verify_database
        engine = load_to_database()
        verify_database(engine)
    else:
        print("[skip-db] Skipping database phase.")

    # ------------------------------------------------------------------
    # 5. Documents
    # ------------------------------------------------------------------
    banner("[5/9] PHASE 5 - DOCUMENT CREATION")
    from scripts.phase5_documents import build_documents
    documents = build_documents()

    # ------------------------------------------------------------------
    # 6. Embeddings
    # ------------------------------------------------------------------
    banner("[6/9] PHASE 6 - EMBEDDING GENERATION (this can take ~1-2 min)")
    from scripts.phase6_embeddings import generate_embeddings
    embeddings = generate_embeddings(documents)

    # ------------------------------------------------------------------
    # 7. FAISS index
    # ------------------------------------------------------------------
    banner("[7/9] PHASE 7 - FAISS VECTOR DATABASE")
    from scripts.phase7_faiss import build_faiss_index
    build_faiss_index()

    # ------------------------------------------------------------------
    # 8. Retrieval smoke test
    # ------------------------------------------------------------------
    banner("[8/9] PHASE 8 - RETRIEVAL SMOKE TEST")
    from backend.search import NetflixRetriever
    retr = NetflixRetriever()
    for q in [
        "Indian TV shows",
        "action movies from 2020",
        "documentaries about nature",
    ]:
        print(f"\nQ: {q}")
        for hit in retr.search(q, top_k=3):
            print(f"  #{hit['rank']} score={hit['score']:.3f}  {hit['title']}")

    # ------------------------------------------------------------------
    # 9. RAG end-to-end test
    # ------------------------------------------------------------------
    banner("[9/9] PHASE 9 - RAG PIPELINE TEST")
    from backend.rag import answer_question
    for q in [
        "Recommend Indian TV shows.",
        "Show me action movies released in 2020.",
    ]:
        result = answer_question(q)
        print(f"\nQ: {result['question']}")
        print(f"A: {result['answer']}")
        print("Sources:")
        for s in result["sources"]:
            print(f"  - {s['title']} ({s['type']})")

    banner(f"PIPELINE COMPLETE in {time.time() - started:.1f}s", char="*")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-db", action="store_true",
                        help="Skip the PostgreSQL/database phase.")
    args = parser.parse_args()
    main(skip_db=args.skip_db)
