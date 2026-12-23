"""Unified Price Snapshot & Merged History Data Loader for SmartCart AI.

Role: Ayushi Shukla (23ESKCS039) - Data Engineering, Scraping Integration & ML Pipeline

Ensures all downstream analytical and AI engines (Recommendations, Budget Planner,
Fake Discount Detector, Deal Alerts, Chatbot, and ML Retrainer) seamlessly consume the
freshest verified scraped observations (`scraped_prices_latest.csv`, `scraped_price_history.csv`)
when available, falling back cleanly to curated baseline files with explicit provenance tracking.
"""

from __future__ import annotations

import logging
from pathlib import Path
import sys
from typing import Optional, Tuple
import pandas as pd

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

PROCESSED_DIR = BASE_DIR / "data" / "processed"
SCRAPED_LATEST_CSV = PROCESSED_DIR / "scraped_prices_latest.csv"
SCRAPED_HISTORY_CSV = PROCESSED_DIR / "scraped_price_history.csv"
PROCESSED_PRICES_CSV = PROCESSED_DIR / "processed_prices.csv"
HISTORICAL_CLEAN_CSV = PROCESSED_DIR / "historical_prices_clean.csv"


def load_latest_snapshot(prefer_scraped: bool = True) -> Tuple[pd.DataFrame, str]:
    """Load the freshest valid price snapshot and return (DataFrame, source_label).

    When `prefer_scraped=True` and `scraped_prices_latest.csv` exists with records,
    uses the freshly scraped snapshot (which includes extracted `mrp` and `source`).
    Otherwise falls back to `processed_prices.csv` or the latest rows of
    `historical_prices_clean.csv`.
    """
    if prefer_scraped and SCRAPED_LATEST_CSV.exists():
        scraped_df = pd.read_csv(SCRAPED_LATEST_CSV)
        if not scraped_df.empty:
            sources = scraped_df["source"].dropna().unique().tolist() if "source" in scraped_df.columns else ["scraped"]
            return scraped_df, f"scraped:{','.join(str(s) for s in sources)}"

    if PROCESSED_PRICES_CSV.exists():
        proc_df = pd.read_csv(PROCESSED_PRICES_CSV)
        if not proc_df.empty:
            return proc_df, "demo:processed_prices"

    if HISTORICAL_CLEAN_CSV.exists():
        hist_df = pd.read_csv(HISTORICAL_CLEAN_CSV)
        if not hist_df.empty:
            latest = hist_df.sort_values("recorded_at").groupby(["product_id", "platform_id"]).last().reset_index()
            return latest, "demo:historical_latest"

    return pd.DataFrame(), "unavailable"


def load_merged_history(include_scraped_history: bool = True) -> pd.DataFrame:
    """Load canonical historical observations merged with accumulated scraped history.

    Preserves `source` column so `demo` vs `snapshot_html` vs `authorized` records
    remain transparently distinguishable, and deduplicates on `(product_id, platform_id, recorded_at)`.
    """
    frames = []

    if HISTORICAL_CLEAN_CSV.exists():
        hist_df = pd.read_csv(HISTORICAL_CLEAN_CSV)
        if not hist_df.empty:
            if "source" not in hist_df.columns:
                hist_df["source"] = "demo"
            frames.append(hist_df)

    if include_scraped_history and SCRAPED_HISTORY_CSV.exists():
        scraped_hist = pd.read_csv(SCRAPED_HISTORY_CSV)
        if not scraped_hist.empty:
            if "source" not in scraped_hist.columns:
                scraped_hist["source"] = "scraped"
            frames.append(scraped_hist)

    if not frames:
        return pd.DataFrame()

    combined = pd.concat(frames, ignore_index=True, sort=False)
    combined["_ts_sort"] = pd.to_datetime(combined["recorded_at"], utc=True, errors="coerce")
    combined = combined.dropna(subset=["_ts_sort"]).sort_values(
        ["product_id", "platform_id", "_ts_sort"]
    )
    # Keep newest provenance record if exact timestamp collides
    combined = combined.drop_duplicates(
        subset=["product_id", "platform_id", "recorded_at"], keep="last"
    ).drop(columns=["_ts_sort"]).reset_index(drop=True)

    return combined
