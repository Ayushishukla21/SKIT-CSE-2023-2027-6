"""Backend Collector Feed Exporter for SmartCart AI.

Role: Ayushi Shukla (23ESKCS039) - Data Engineering & Backend Integration Layer

Exports normalized price snapshots (`scraped_prices_latest.csv` or genuine feed DataFrame)
into per-platform JSON files under `data/processed/feeds/`:
- `blinkit_feed.json`           -> SMARTCART_BLINKIT_FEED_FILE
- `zepto_feed.json`             -> SMARTCART_ZEPTO_FEED_FILE
- `instamart_feed.json`         -> SMARTCART_INSTAMART_FEED_FILE
- `flipkart_minutes_feed.json`  -> SMARTCART_FLIPKART_MINUTES_FEED_FILE

All records adhere strictly to `smartcart-backend/backend/app/collectors/base.py`
(`normalize_raw_item` & `match_catalog_product`) and `price_monitor_service.listing_matches`.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional
import pandas as pd

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

PROCESSED_DIR = BASE_DIR / "data" / "processed"
FEEDS_DIR = PROCESSED_DIR / "feeds"
SCRAPED_LATEST_CSV = PROCESSED_DIR / "scraped_prices_latest.csv"

PLATFORM_FILENAMES: Dict[int, str] = {
    1: "blinkit_feed.json",
    2: "zepto_feed.json",
    3: "instamart_feed.json",
    4: "flipkart_minutes_feed.json",
}


def export_collector_feeds(
    source_df: Optional[pd.DataFrame] = None,
    pincode: str = "302017",
    default_source: str = "demo",
    output_dir: Optional[Path] = None,
) -> Dict[int, Path]:
    """Export per-platform JSON feeds ready for smartcart-backend collectors."""
    if source_df is None:
        if not SCRAPED_LATEST_CSV.exists():
            raise FileNotFoundError(f"{SCRAPED_LATEST_CSV} not found.")
        df = pd.read_csv(SCRAPED_LATEST_CSV)
    else:
        df = source_df.copy()

    target_dir = output_dir or FEEDS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    written: Dict[int, Path] = {}

    for plat_id, filename in PLATFORM_FILENAMES.items():
        sub = df[df["platform_id"] == plat_id] if not df.empty else pd.DataFrame()
        items: List[Dict[str, Any]] = []

        for _, row in sub.iterrows():
            available = str(row.get("available", True)).strip().lower() in ("true", "1", "yes")
            price_val = None if not available or pd.isna(row.get("price")) else round(float(row["price"]), 2)
            mrp_val = None if pd.isna(row.get("mrp")) else round(float(row["mrp"]), 2)

            src_raw = str(row.get("source") or default_source).strip().lower()
            backend_source = src_raw if src_raw in ("demo", "manual", "authorized") else default_source

            record: Dict[str, Any] = {
                "product_id": int(row["product_id"]),
                "name": str(row.get("name") or row["product_name"]).strip(),
                "brand": str(row["brand"]).strip(),
                "quantity": float(row["quantity"]),
                "unit": str(row["unit"]).strip(),
                "price": price_val,
                "available": available,
                "currency": str(row.get("currency") or "INR").strip().upper(),
                "observed_at": str(row.get("observed_at") or row["recorded_at"]).strip(),
                "source": backend_source,
                "pincode": pincode,
            }
            if mrp_val is not None and mrp_val > 0:
                record["mrp"] = mrp_val
            if pd.notna(row.get("discount_amount")) and float(row["discount_amount"]) > 0:
                record["discount_amount"] = round(float(row["discount_amount"]), 2)
            items.append(record)

        out_path = target_dir / filename
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump({"platform_id": plat_id, "pincode": pincode, "items": items}, f, indent=2)
        written[plat_id] = out_path
        logger.info(f"Exported {len(items)} collector feed records -> {out_path}")

    return written


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    paths = export_collector_feeds()
    for pid, p in paths.items():
        print(f"Platform {pid} feed written to: {p}")
