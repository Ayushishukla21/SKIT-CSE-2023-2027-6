"""Idempotent Scrape-to-History Ingestion Bridge for SmartCart AI.

Role: Ayushi Shukla (23ESKCS039) - Data Engineering & Web Scraping Module

Transforms latest scraped records into an append-only, deduplicated scraped history log
(`data/processed/scraped_price_history.csv`) and a clean backend-ready delta CSV
(`data/processed/pending_backend_updates.csv`), mirroring SRS Section 1.1 &
price_monitor_service.py idempotency rules (inserted / updated / unchanged / stale).
"""

from __future__ import annotations

import logging
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional, Tuple
import pandas as pd

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

PROCESSED_DIR = BASE_DIR / "data" / "processed"
SCRAPED_LATEST_CSV = PROCESSED_DIR / "scraped_prices_latest.csv"
SCRAPED_HISTORY_CSV = PROCESSED_DIR / "scraped_price_history.csv"
PENDING_UPDATES_CSV = PROCESSED_DIR / "pending_backend_updates.csv"

HISTORY_COLUMNS = [
    "product_id",
    "product_name",
    "brand",
    "category",
    "platform_id",
    "platform",
    "price",
    "currency",
    "available",
    "recorded_at",
    "quantity",
    "unit",
    "source",
]

BACKEND_DELTA_COLUMNS = [
    "product_id",
    "platform_id",
    "price",
    "available",
    "currency",
    "observed_at",
    "source",
    "name",
    "brand",
    "quantity",
    "unit",
]


class ScrapeIngestionBridge:
    """Applies idempotent change-only history accumulation over scraped price batches."""

    def __init__(
        self,
        history_path: Optional[Path] = None,
        pending_updates_path: Optional[Path] = None,
    ) -> None:
        self.history_path = history_path or SCRAPED_HISTORY_CSV
        self.pending_updates_path = pending_updates_path or PENDING_UPDATES_CSV

    def _load_existing_history(self) -> pd.DataFrame:
        if self.history_path.exists():
            df = pd.read_csv(self.history_path)
            if not df.empty:
                return df
        return pd.DataFrame(columns=HISTORY_COLUMNS)

    def _same_price(self, p1: Any, p2: Any) -> bool:
        p1_na = pd.isna(p1)
        p2_na = pd.isna(p2)
        if p1_na or p2_na:
            return p1_na and p2_na
        return round(float(p1), 2) == round(float(p2), 2)

    def ingest(
        self,
        scraped_df: Optional[pd.DataFrame] = None,
        export_files: bool = True,
    ) -> Dict[str, Any]:
        """Compare scraped batch against prior scraped history; append only new/changed records."""
        if scraped_df is None:
            if not SCRAPED_LATEST_CSV.exists():
                raise FileNotFoundError(f"{SCRAPED_LATEST_CSV} not found. Run ScraperService first.")
            incoming_df = pd.read_csv(SCRAPED_LATEST_CSV)
        else:
            incoming_df = scraped_df.copy()

        history_df = self._load_existing_history()

        # Index latest stored record per (product_id, platform_id)
        latest_state: Dict[Tuple[int, int], Dict[str, Any]] = {}
        if not history_df.empty:
            sorted_hist = history_df.sort_values("recorded_at")
            for (pid, plat_id), grp in sorted_hist.groupby(["product_id", "platform_id"]):
                latest_state[(int(pid), int(plat_id))] = grp.iloc[-1].to_dict()

        counts = {"inserted": 0, "updated": 0, "unchanged": 0, "stale": 0}
        new_history_rows: List[Dict[str, Any]] = []
        delta_rows: List[Dict[str, Any]] = []

        for _, row in incoming_df.iterrows():
            pid = int(row["product_id"])
            plat_id = int(row["platform_id"])
            available = str(row["available"]).strip().lower() in ("true", "1", "yes")
            price = None if not available or pd.isna(row.get("price")) else round(float(row["price"]), 2)
            recorded_at = str(row.get("recorded_at") or row.get("observed_at"))
            observed_dt = pd.to_datetime(recorded_at, utc=True, errors="coerce")
            if pd.isna(observed_dt):
                counts["stale"] += 1
                continue

            key = (pid, plat_id)
            prior = latest_state.get(key)

            if prior is None:
                status = "inserted"
            else:
                prior_dt = pd.to_datetime(prior["recorded_at"], utc=True, errors="coerce")
                if pd.notna(prior_dt) and observed_dt < prior_dt:
                    counts["stale"] += 1
                    continue

                prior_avail = str(prior["available"]).strip().lower() in ("true", "1", "yes")
                same_state = (
                    prior_avail == available
                    and self._same_price(prior.get("price"), price)
                    and str(prior.get("currency", "INR")) == str(row.get("currency", "INR"))
                )
                if same_state:
                    counts["unchanged"] += 1
                    continue
                status = "updated"

            counts[status] += 1
            hist_entry = {
                "product_id": pid,
                "product_name": row["product_name"],
                "brand": row["brand"],
                "category": row["category"],
                "platform_id": plat_id,
                "platform": row["platform"],
                "price": price,
                "currency": str(row.get("currency") or "INR"),
                "available": available,
                "recorded_at": recorded_at,
                "quantity": float(row["quantity"]),
                "unit": str(row["unit"]),
                "source": str(row.get("source") or "snapshot_html"),
            }
            new_history_rows.append(hist_entry)
            latest_state[key] = hist_entry

            delta_rows.append({
                "product_id": pid,
                "platform_id": plat_id,
                "price": price,
                "available": available,
                "currency": str(row.get("currency") or "INR"),
                "observed_at": recorded_at,
                "source": "authorized" if hist_entry["source"] == "authorized" else "demo",
                "name": row["product_name"],
                "brand": row["brand"],
                "quantity": float(row["quantity"]),
                "unit": str(row["unit"]),
            })

        if new_history_rows:
            appended_df = pd.DataFrame(new_history_rows, columns=HISTORY_COLUMNS)
            updated_history_df = (
                appended_df
                if history_df.empty
                else pd.concat([history_df, appended_df], ignore_index=True)
            )
            updated_history_df = updated_history_df.sort_values(
                ["product_id", "platform_id", "recorded_at"]
            ).reset_index(drop=True)
        else:
            updated_history_df = history_df

        pending_df = pd.DataFrame(delta_rows, columns=BACKEND_DELTA_COLUMNS)

        if export_files:
            self.history_path.parent.mkdir(parents=True, exist_ok=True)
            updated_history_df.to_csv(self.history_path, index=False)
            pending_df.to_csv(self.pending_updates_path, index=False)
            logger.info(
                f"Ingestion summary: {counts} | total scraped history rows={len(updated_history_df)}"
            )

        return {
            "counts": counts,
            "total_history_rows": len(updated_history_df),
            "pending_updates_count": len(pending_df),
            "history_df": updated_history_df,
            "pending_df": pending_df,
        }
