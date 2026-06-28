"""
PHASE 1: DATA LOADING
======================
Objective: Load the Netflix Titles dataset and perform initial exploration.

Tasks:
    - Read CSV using Pandas.
    - Display head().
    - Display info().
    - Display shape.
    - Display columns.
    - Check missing values.
    - Check duplicates.
"""

import pandas as pd
import numpy as np
from pathlib import Path


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
DATA_DIR = Path(__file__).resolve().parent.parent / "dataset"
RAW_CSV = DATA_DIR / "netflix_titles.csv"


def load_dataset(csv_path: Path = RAW_CSV) -> pd.DataFrame:
    """Load the Netflix Titles CSV into a pandas DataFrame."""
    print(f"[INFO] Loading dataset from: {csv_path}")
    df = pd.read_csv(csv_path)
    print(f"[OK] Dataset loaded.\n")
    return df


def inspect_dataset(df: pd.DataFrame) -> None:
    """Run a structured set of inspection prints on the dataframe."""
    print("=" * 70)
    print("PHASE 1 - DATA LOADING & INITIAL EXPLORATION")
    print("=" * 70)

    # ---- Head ----
    print("\n--- First 5 Rows (head) ---")
    print(df.head().to_string())

    # ---- Shape ----
    print("\n--- Shape ---")
    print(f"Rows    : {df.shape[0]}")
    print(f"Columns : {df.shape[1]}")

    # ---- Columns ----
    print("\n--- Columns ---")
    for i, col in enumerate(df.columns, 1):
        print(f"{i:>2}. {col}")

    # ---- Info ----
    print("\n--- DataFrame Info ---")
    df.info(buf=None)
    print()

    # ---- Missing values ----
    print("--- Missing Values per Column ---")
    missing = df.isnull().sum()
    missing_pct = (df.isnull().mean() * 100).round(2)
    missing_df = pd.DataFrame(
        {"missing_count": missing, "missing_percent": missing_pct}
    )
    print(missing_df.to_string())

    # ---- Duplicates ----
    print("\n--- Duplicate Rows ---")
    n_dup = df.duplicated().sum()
    print(f"Number of duplicate rows: {n_dup}")

    # ---- Data types ----
    print("\n--- Data Types ---")
    print(df.dtypes.to_string())

    print("\n" + "=" * 70)
    print("[DONE] Phase 1 complete.")
    print("=" * 70)


if __name__ == "__main__":
    df = load_dataset()
    inspect_dataset(df)
