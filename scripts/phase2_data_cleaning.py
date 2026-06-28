"""
PHASE 2: DATA CLEANING
=======================
Objective: Clean the raw Netflix dataset and produce a curated CSV.

Tasks:
    - Fill missing values.
    - Handle nulls.
    - Remove invalid records.
    - Remove duplicates.
    - Save cleaned dataset to netflix_cleaned.csv.
"""

import pandas as pd
import numpy as np
from pathlib import Path


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
DATA_DIR = Path(__file__).resolve().parent.parent / "dataset"
RAW_CSV = DATA_DIR / "netflix_titles.csv"
CLEAN_CSV = DATA_DIR / "netflix_cleaned.csv"


# Columns where a missing value should be filled with a friendly placeholder
# rather than dropped - so that we don't lose valid rows of data.
PLACEHOLDER_FILL = {
    "director": "Unknown Director",
    "cast": "Unknown Cast",
    "country": "Unknown Country",
    "rating": "Not Rated",
    "duration": "Unknown Duration",
}


def load_raw(csv_path: Path = RAW_CSV) -> pd.DataFrame:
    """Load the raw Netflix Titles CSV."""
    print(f"[INFO] Loading raw dataset: {csv_path}")
    df = pd.read_csv(csv_path)
    print(f"[OK] Raw dataset rows: {len(df):,}")
    return df


def fill_missing(df: pd.DataFrame) -> pd.DataFrame:
    """Fill missing values in known string columns with placeholders."""
    df = df.copy()
    for col, placeholder in PLACEHOLDER_FILL.items():
        if col in df.columns:
            n_before = df[col].isnull().sum()
            df[col] = df[col].fillna(placeholder)
            print(f"  - Filled {n_before:>4} missing values in '{col}' with '{placeholder}'")
    return df


def handle_remaining_nulls(df: pd.DataFrame) -> pd.DataFrame:
    """
    Handle remaining nulls:
        - 'date_added' is dropped only if it is missing AND release_year is invalid.
        - Rows with no usable title or description are dropped (cannot be embedded).
    """
    df = df.copy()
    before = len(df)

    # Critical columns: a row needs at least a title and a description to be useful.
    critical_cols = ["title", "description"]
    df = df.dropna(subset=critical_cols)

    # Date added: convert to datetime, leave NaT for unparseable values.
    df["date_added"] = pd.to_datetime(df["date_added"], errors="coerce")

    after = len(df)
    print(f"  - Dropped {before - after} rows with missing critical fields.")
    return df


def remove_invalid_records(df: pd.DataFrame) -> pd.DataFrame:
    """Drop rows where key metadata is invalid."""
    df = df.copy()
    before = len(df)

    # release_year must be a 4-digit number that looks like a year.
    df = df[df["release_year"].between(1900, 2030, inclusive="both")]

    # Strip and normalise string columns.
    for col in df.select_dtypes(include="object").columns:
        df[col] = df[col].astype(str).str.strip()
        # Restore placeholder in case stripping produced empty strings.
        df[col] = df[col].replace({"nan": np.nan, "": np.nan})
        if col in PLACEHOLDER_FILL:
            df[col] = df[col].fillna(PLACEHOLDER_FILL[col])

    after = len(df)
    print(f"  - Removed {before - after} invalid records.")
    return df


def remove_duplicates(df: pd.DataFrame) -> pd.DataFrame:
    """Remove exact duplicates and any duplicates on (title, release_year)."""
    df = df.copy()
    before = len(df)

    df = df.drop_duplicates()
    df = df.drop_duplicates(subset=["title", "release_year"], keep="first")

    after = len(df)
    print(f"  - Removed {before - after} duplicate rows.")
    return df


def create_cleaned_dataset(df: pd.DataFrame, out_path: Path = CLEAN_CSV) -> pd.DataFrame:
    """Persist the cleaned dataset to disk."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out_path, index=False)
    print(f"[OK] Cleaned dataset saved to: {out_path}")
    print(f"[OK] Cleaned dataset rows: {len(df):,}")
    return df


def clean_pipeline(df: pd.DataFrame) -> pd.DataFrame:
    """End-to-end cleaning pipeline."""
    print("=" * 70)
    print("PHASE 2 - DATA CLEANING PIPELINE")
    print("=" * 70)

    print("\n[STEP 1] Filling missing categorical fields")
    df = fill_missing(df)

    print("\n[STEP 2] Handling remaining nulls")
    df = handle_remaining_nulls(df)

    print("\n[STEP 3] Removing invalid records")
    df = remove_invalid_records(df)

    print("\n[STEP 4] Removing duplicates")
    df = remove_duplicates(df)

    print("\n[STEP 5] Saving cleaned dataset")
    df = create_cleaned_dataset(df)

    print("\n--- Missing values AFTER cleaning ---")
    print(df.isnull().sum().to_string())

    print("\n" + "=" * 70)
    print("[DONE] Phase 2 complete.")
    print("=" * 70)
    return df


if __name__ == "__main__":
    df_raw = load_raw()
    df_clean = clean_pipeline(df_raw)
