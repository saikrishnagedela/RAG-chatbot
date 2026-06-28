"""
PHASE 3: EXPLORATORY DATA ANALYSIS
====================================
Objective: Generate visualisations that describe the Netflix catalogue.

Visualisations produced:
    1. Movies vs TV Shows
    2. Content by year added
    3. Top countries
    4. Top ratings
    5. Release year distribution
    6. Missing values heatmap
    7. Genre analysis
"""

from pathlib import Path
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
DATA_DIR = Path(__file__).resolve().parent.parent / "dataset"
CLEAN_CSV = DATA_DIR / "netflix_cleaned.csv"
CHARTS_DIR = Path(__file__).resolve().parent.parent / "charts"


# Apply consistent theme.
sns.set_theme(style="whitegrid", context="notebook")
PALETTE = sns.color_palette("Set2")


def _ensure_charts_dir() -> Path:
    CHARTS_DIR.mkdir(parents=True, exist_ok=True)
    return CHARTS_DIR


def plot_movies_vs_tvshows(df: pd.DataFrame, out_dir: Path) -> None:
    """1. Movies vs TV Shows (count + percentage)."""
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))

    counts = df["type"].value_counts()
    axes[0].bar(counts.index, counts.values, color=PALETTE[: len(counts)])
    axes[0].set_title("Movies vs TV Shows (Count)")
    axes[0].set_ylabel("Count")

    axes[1].pie(
        counts.values,
        labels=counts.index,
        autopct="%1.1f%%",
        colors=PALETTE[: len(counts)],
        startangle=90,
    )
    axes[1].set_title("Movies vs TV Shows (Share)")

    fig.tight_layout()
    fig.savefig(out_dir / "01_movies_vs_tvshows.png", dpi=150)
    plt.close(fig)
    print("[OK] Saved: 01_movies_vs_tvshows.png")


def plot_content_by_year(df: pd.DataFrame, out_dir: Path) -> None:
    """2. Content added by year."""
    df = df.copy()
    df["year_added"] = df["date_added"].dt.year
    yearly = (
        df.dropna(subset=["year_added"])
        .groupby(["year_added", "type"])
        .size()
        .unstack(fill_value=0)
        .sort_index()
    )

    fig, ax = plt.subplots(figsize=(12, 5))
    yearly.plot(kind="bar", stacked=True, ax=ax, color=PALETTE[:2])
    ax.set_title("Content Added to Netflix by Year")
    ax.set_xlabel("Year Added")
    ax.set_ylabel("Number of Titles")
    ax.legend(title="Type")
    fig.tight_layout()
    fig.savefig(out_dir / "02_content_by_year.png", dpi=150)
    plt.close(fig)
    print("[OK] Saved: 02_content_by_year.png")


def plot_top_countries(df: pd.DataFrame, out_dir: Path, top_n: int = 15) -> None:
    """3. Top countries (multi-country rows are split before counting)."""
    countries = (
        df.dropna(subset=["country"])
        .assign(country=df["country"].str.split(", "))
        .explode("country")
    )
    top = countries["country"].value_counts().head(top_n)

    fig, ax = plt.subplots(figsize=(10, 6))
    sns.barplot(x=top.values, y=top.index, ax=ax, palette="viridis")
    ax.set_title(f"Top {top_n} Countries by Number of Titles")
    ax.set_xlabel("Number of Titles")
    ax.set_ylabel("Country")
    fig.tight_layout()
    fig.savefig(out_dir / "03_top_countries.png", dpi=150)
    plt.close(fig)
    print(f"[OK] Saved: 03_top_countries.png ({top_n} countries)")


def plot_top_ratings(df: pd.DataFrame, out_dir: Path) -> None:
    """4. Distribution of content ratings."""
    order = df["rating"].value_counts().index
    fig, ax = plt.subplots(figsize=(10, 5))
    sns.countplot(y="rating", data=df, order=order, ax=ax, palette="magma")
    ax.set_title("Distribution of Content Ratings")
    ax.set_xlabel("Count")
    ax.set_ylabel("Rating")
    fig.tight_layout()
    fig.savefig(out_dir / "04_top_ratings.png", dpi=150)
    plt.close(fig)
    print("[OK] Saved: 04_top_ratings.png")


def plot_release_year_distribution(df: pd.DataFrame, out_dir: Path) -> None:
    """5. Release year distribution (histogram + KDE)."""
    fig, ax = plt.subplots(figsize=(12, 5))
    sns.histplot(
        data=df,
        x="release_year",
        bins=40,
        kde=True,
        hue="type",
        multiple="stack",
        palette=PALETTE[:2],
        ax=ax,
    )
    ax.set_title("Distribution of Release Years")
    ax.set_xlabel("Release Year")
    ax.set_ylabel("Number of Titles")
    fig.tight_layout()
    fig.savefig(out_dir / "05_release_year_distribution.png", dpi=150)
    plt.close(fig)
    print("[OK] Saved: 05_release_year_distribution.png")


def plot_missing_values_heatmap(df_raw: pd.DataFrame, out_dir: Path) -> None:
    """6. Heatmap of missing values for the raw dataset (pre-cleaning)."""
    fig, ax = plt.subplots(figsize=(10, 6))
    sns.heatmap(df_raw.isnull(), cbar=False, cmap="viridis", ax=ax, yticklabels=False)
    ax.set_title("Missing Values Heatmap (Raw Dataset)")
    ax.set_xlabel("Columns")
    ax.set_ylabel("Rows")
    fig.tight_layout()
    fig.savefig(out_dir / "06_missing_values_heatmap.png", dpi=150)
    plt.close(fig)
    print("[OK] Saved: 06_missing_values_heatmap.png")


def plot_genre_analysis(df: pd.DataFrame, out_dir: Path, top_n: int = 20) -> None:
    """7. Top genres by frequency (multi-genre rows are split before counting)."""
    genres = (
        df.dropna(subset=["listed_in"])
        .assign(listed_in=df["listed_in"].str.split(", "))
        .explode("listed_in")
    )
    top = genres["listed_in"].value_counts().head(top_n)

    fig, ax = plt.subplots(figsize=(10, 7))
    sns.barplot(x=top.values, y=top.index, ax=ax, palette="cubehelix")
    ax.set_title(f"Top {top_n} Genres")
    ax.set_xlabel("Number of Titles")
    ax.set_ylabel("Genre")
    fig.tight_layout()
    fig.savefig(out_dir / "07_genre_analysis.png", dpi=150)
    plt.close(fig)
    print(f"[OK] Saved: 07_genre_analysis.png ({top_n} genres)")


def run_eda(clean_path: Path = CLEAN_CSV) -> None:
    """Run all EDA visualisations."""
    print("=" * 70)
    print("PHASE 3 - EXPLORATORY DATA ANALYSIS")
    print("=" * 70)

    out_dir = _ensure_charts_dir()
    df = pd.read_csv(clean_path)
    # Re-parse date column so we can extract the year reliably.
    df["date_added"] = pd.to_datetime(df["date_added"], errors="coerce")
    print(f"[INFO] Loaded {len(df):,} cleaned rows from {clean_path.name}")

    plot_movies_vs_tvshows(df, out_dir)
    plot_content_by_year(df, out_dir)
    plot_top_countries(df, out_dir)
    plot_top_ratings(df, out_dir)
    plot_release_year_distribution(df, out_dir)
    plot_genre_analysis(df, out_dir)

    # Heatmap uses the *raw* dataset so missing values are visible.
    raw_csv = DATA_DIR / "netflix_titles.csv"
    if raw_csv.exists():
        df_raw = pd.read_csv(raw_csv)
        plot_missing_values_heatmap(df_raw, out_dir)

    print("\n" + "=" * 70)
    print(f"[DONE] Phase 3 complete. Charts saved to: {out_dir}")
    print("=" * 70)


if __name__ == "__main__":
    run_eda()
