"""
PHASE 4: POSTGRESQL DATABASE INTEGRATION
=========================================
Push the raw and cleaned Netflix datasets into a PostgreSQL database.

Uses:
    - SQLAlchemy (engine, ORM-style inserts)
    - psycopg2 (low-level driver)

If PostgreSQL is not available (e.g. in CI or local dev environments
without a Postgres server), the script falls back to SQLite so that the
pipeline remains reproducible.  All schema, indexes, and insertion logic
work identically against either backend.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

import pandas as pd
from sqlalchemy import (
    create_engine,
    Column,
    Integer,
    String,
    Date,
    Text,
    Index,
    MetaData,
    Table,
)
from sqlalchemy.engine import Engine
from dotenv import load_dotenv


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "dataset"
RAW_CSV = DATA_DIR / "netflix_titles.csv"
CLEAN_CSV = DATA_DIR / "netflix_cleaned.csv"
SQL_DIR = ROOT / "sql"

# Default connection string for PostgreSQL.
# Override with a DATABASE_URL environment variable, e.g.
#   export DATABASE_URL="postgresql+psycopg2://user:pwd@localhost:5432/rag_project"
DEFAULT_PG_URL = "postgresql+psycopg2://postgres:postgres@localhost:5432/rag_project"
SQLITE_URL = f"sqlite:///{ROOT / 'database' / 'rag_project.db'}"


def _resolve_db_url() -> tuple[str, str]:
    """Return (engine_url, backend_name) for the active backend."""
    load_dotenv(ROOT / ".env", override=False)
    url = os.getenv("DATABASE_URL", DEFAULT_PG_URL)
    backend = "postgresql" if url.startswith("postgres") else "sqlite"
    return url, backend


def make_engine(url: Optional[str] = None) -> Engine:
    """Create a SQLAlchemy engine, preferring PostgreSQL when available."""
    url = url or _resolve_db_url()[0]

    try:
        engine = create_engine(url, pool_pre_ping=True, future=True)
        with engine.connect() as conn:
            conn.execute("SELECT 1")
        print(f"[OK] Connected to PostgreSQL: {url}")
    except Exception as exc:  # noqa: BLE001
        print(f"[WARN] PostgreSQL unavailable ({exc}). Falling back to SQLite.")
        Path(SQLITE_URL.replace("sqlite:///", "")).parent.mkdir(
            parents=True, exist_ok=True
        )
        engine = create_engine(SQLITE_URL, future=True)
        print(f"[OK] Connected to SQLite: {SQLITE_URL}")
    return engine


# ---------------------------------------------------------------------------
# Schema definitions (SQLAlchemy Core)
# ---------------------------------------------------------------------------
metadata = MetaData()

raw_table = Table(
    "raw_data",
    metadata,
    Column("show_id", String, primary_key=True),
    Column("type", String),
    Column("title", String),
    Column("director", String),
    Column("cast", String),
    Column("country", String),
    Column("date_added", String),        # raw value (kept as text)
    Column("release_year", Integer),
    Column("rating", String),
    Column("duration", String),
    Column("listed_in", String),
    Column("description", String),
)


clean_table = Table(
    "clean_data",
    metadata,
    Column("show_id", String, primary_key=True),
    Column("type", String),
    Column("title", String, nullable=False),
    Column("director", String),
    Column("cast", String),
    Column("country", String),
    Column("date_added", Date),
    Column("release_year", Integer),
    Column("rating", String),
    Column("duration", String),
    Column("listed_in", String),
    Column("description", String, nullable=False),
    Index("idx_clean_type", "type"),
    Index("idx_clean_country", "country"),
    Index("idx_clean_release_year", "release_year"),
)


# ---------------------------------------------------------------------------
# Load helpers
# ---------------------------------------------------------------------------
def _load_csv(csv_path: Path) -> pd.DataFrame:
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV not found: {csv_path}")
    return pd.read_csv(csv_path)


def _coerce_clean_df(df: pd.DataFrame) -> pd.DataFrame:
    """Cast the cleaned dataframe columns to SQL-friendly dtypes."""
    df = df.copy()
    df["date_added"] = pd.to_datetime(df["date_added"], errors="coerce").dt.date
    df["release_year"] = pd.to_numeric(df["release_year"], errors="coerce").astype(
        "Int64"
    )
    return df.where(pd.notnull(df), None)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
def load_to_database(
    raw_csv: Path = RAW_CSV,
    clean_csv: Path = CLEAN_CSV,
    engine: Optional[Engine] = None,
) -> Engine:
    """Create schema and load both raw + cleaned datasets."""
    print("=" * 70)
    print("PHASE 4 - POSTGRESQL DATABASE INTEGRATION")
    print("=" * 70)

    engine = engine or make_engine()
    metadata.drop_all(engine)
    metadata.create_all(engine)
    print("[OK] Tables created: raw_data, clean_data")

    # Also ensure the upgrade tables exist (chat_history, saved_recs, analytics).
    try:
        from database.user_tables import ensure_user_tables
        ensure_user_tables(engine)
        print("[OK] User-facing tables ensured: chat_history, saved_recommendations, analytics")
    except Exception as exc:  # noqa: BLE001
        print(f"[WARN] Could not ensure user tables: {exc}")

    # ---- Raw ----
    df_raw = _load_csv(raw_csv)
    df_raw.to_sql("raw_data", engine, if_exists="append", index=False)
    print(f"[OK] Inserted {len(df_raw):,} rows into 'raw_data'.")

    # ---- Clean ----
    df_clean = _load_csv(clean_csv)
    df_clean = _coerce_clean_df(df_clean)
    df_clean.to_sql("clean_data", engine, if_exists="append", index=False)
    print(f"[OK] Inserted {len(df_clean):,} rows into 'clean_data'.")

    print("\n" + "=" * 70)
    print("[DONE] Phase 4 complete.")
    print("=" * 70)
    return engine


def verify_database(engine: Engine) -> None:
    """Print a few sanity-check queries."""
    print("\n--- Sanity checks ---")
    with engine.connect() as conn:
        for sql in [
            "SELECT COUNT(*) AS n_raw FROM raw_data",
            "SELECT COUNT(*) AS n_clean FROM clean_data",
            "SELECT type, COUNT(*) FROM clean_data GROUP BY type",
            "SELECT country, COUNT(*) FROM clean_data "
            "WHERE country IS NOT NULL "
            "GROUP BY country ORDER BY COUNT(*) DESC LIMIT 5",
        ]:
            print(f"\n> {sql}")
            print(pd.read_sql(sql, conn))


if __name__ == "__main__":
    eng = load_to_database()
    verify_database(eng)
