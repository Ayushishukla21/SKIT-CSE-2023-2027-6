"""Non-Demo (Manual & Authorized) Real Observation Ingestion Utility for SmartCart AI.

Role: Ayushi Shukla (23ESKCS039) - Data Engineering & Live Monitoring Bridge

Validates and ingests genuine non-demo observations (`source in ('manual', 'authorized')`)
without polluting or overwriting curated baseline demo files:
- Enforces catalog matching (`name`, `brand`, `quantity`, `unit`), positive INR price
  when available (null/blank when unavailable), and non-future UTC timestamps.
- Appends validated observations idempotently into `data/processed/genuine_price_history.csv`.
- Regenerates per-platform collector JSON feeds in `data/processed/feeds/` ready for
  `smartcart-backend/backend/app/collectors/`.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import logging
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional
import pandas as pd

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from data_pipeline.scraper.collector_feed_exporter import export_collector_feeds

DATA_DIR = BASE_DIR / "data"
PRODUCTS_CSV = DATA_DIR / "products.csv"
PROCESSED_DIR = DATA_DIR / "processed"
GENUINE_HISTORY_CSV = PROCESSED_DIR / "genuine_price_history.csv"
GENUINE_REJECTED_CSV = PROCESSED_DIR / "genuine_rejected_observations.csv"

GENUINE_COLUMNS = [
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
    "pincode",
]

PLATFORM_NAMES = {1: "Blinkit", 2: "Zepto", 3: "Instamart", 4: "Flipkart Minutes"}


class GenuinePriceIngestor:
    """Validates and stores non-demo ('manual' or 'authorized') grocery observations."""

    def __init__(
        self,
        products_csv: Optional[Path] = None,
        genuine_history_path: Optional[Path] = None,
    ) -> None:
        self.products_csv = products_csv or PRODUCTS_CSV
        self.genuine_history_path = genuine_history_path or GENUINE_HISTORY_CSV
        self.catalog = self._load_catalog()

    def _load_catalog(self) -> Dict[int, Dict[str, Any]]:
        df = pd.read_csv(self.products_csv)
        return {int(r["id"]): r.to_dict() for _, r in df.iterrows()}

    def ingest_csv(
        self,
        input_csv: Path,
        default_source: str = "manual",
        default_pincode: str = "302017",
        export_feeds: bool = True,
    ) -> Dict[str, Any]:
        """Validate non-demo CSV records, append idempotently, and optionally export backend feeds."""
        if default_source not in ("manual", "authorized"):
            raise ValueError("GenuinePriceIngestor requires source to be 'manual' or 'authorized'.")
        if not input_csv.exists():
            raise FileNotFoundError(f"Input CSV not found: {input_csv}")

        raw_df = pd.read_csv(input_csv)
        existing_df = (
            pd.read_csv(self.genuine_history_path)
            if self.genuine_history_path.exists()
            else pd.DataFrame(columns=GENUINE_COLUMNS)
        )
        existing_keys = set(
            zip(
                existing_df["product_id"].astype(int),
                existing_df["platform_id"].astype(int),
                existing_df["recorded_at"].astype(str),
            )
        ) if not existing_df.empty else set()

        accepted_rows: List[Dict[str, Any]] = []
        rejected_rows: List[Dict[str, Any]] = []
        now_utc = datetime.now(timezone.utc) + timedelta(minutes=5)

        for idx, row in raw_df.iterrows():
            try:
                pid = int(row["product_id"])
                plat_id = int(row["platform_id"])
                if pid not in self.catalog:
                    raise ValueError(f"Unknown product_id {pid}")
                if plat_id not in PLATFORM_NAMES:
                    raise ValueError(f"Invalid platform_id {plat_id}")

                cat_item = self.catalog[pid]
                src = str(row.get("source") or default_source).strip().lower()
                if src not in ("manual", "authorized"):
                    raise ValueError(f"source must be manual or authorized, got '{src}'")

                # Require metadata confirmation matching catalog
                row_brand = str(row.get("brand") or "").strip().lower()
                row_name = str(row.get("name") or row.get("product_name") or "").strip().lower()
                row_unit = str(row.get("unit") or "").strip().lower()
                row_qty = float(row["quantity"]) if pd.notna(row.get("quantity")) else None

                if row_brand != str(cat_item["brand"]).strip().lower():
                    raise ValueError("Brand does not match canonical catalog")
                if str(cat_item["name"]).strip().lower() not in row_name:
                    raise ValueError("Product name does not match canonical catalog")
                if row_qty is None or float(cat_item["quantity"]) != row_qty or row_unit != str(cat_item["unit"]).strip().lower():
                    raise ValueError("Pack quantity/unit does not match canonical catalog")

                obs_raw = str(row.get("observed_at") or row.get("recorded_at") or "").strip()
                obs_dt = pd.to_datetime(obs_raw, utc=True, errors="raise")
                if obs_dt.to_pydatetime() > now_utc:
                    raise ValueError("observed_at cannot be in the future")
                obs_iso = obs_dt.strftime("%Y-%m-%dT%H:%M:%SZ")

                avail = str(row.get("available", True)).strip().lower() in ("true", "1", "yes")
                if avail:
                    price = row.get("price")
                    if pd.isna(price) or float(price) <= 0:
                        raise ValueError("Available item must have positive numeric price")
                    clean_price: Optional[float] = round(float(price), 2)
                else:
                    clean_price = None

                currency = str(row.get("currency") or "INR").strip().upper()
                if currency != "INR":
                    raise ValueError("Only INR currency supported")

                pincode = str(row.get("pincode") or default_pincode).strip()
                if len(pincode) != 6 or not pincode.isdigit():
                    raise ValueError(f"Invalid 6-digit Indian pincode: {pincode}")

                key = (pid, plat_id, obs_iso)
                if key in existing_keys:
                    continue
                existing_keys.add(key)

                accepted_rows.append({
                    "product_id": pid,
                    "product_name": cat_item["name"],
                    "brand": cat_item["brand"],
                    "category": cat_item["category"],
                    "platform_id": plat_id,
                    "platform": PLATFORM_NAMES[plat_id],
                    "price": clean_price,
                    "currency": currency,
                    "available": avail,
                    "recorded_at": obs_iso,
                    "quantity": float(cat_item["quantity"]),
                    "unit": cat_item["unit"],
                    "source": src,
                    "pincode": pincode,
                })
            except Exception as exc:
                rejected_rows.append({"row_index": int(idx), "reason": str(exc)})

        if accepted_rows:
            appended = pd.DataFrame(accepted_rows, columns=GENUINE_COLUMNS)
            combined = appended if existing_df.empty else pd.concat([existing_df, appended], ignore_index=True)
            combined = combined.sort_values(["product_id", "platform_id", "recorded_at"]).reset_index(drop=True)
        else:
            combined = existing_df

        self.genuine_history_path.parent.mkdir(parents=True, exist_ok=True)
        combined.to_csv(self.genuine_history_path, index=False)

        if rejected_rows:
            rej_path = self.genuine_history_path.parent / "genuine_rejected_observations.csv"
            pd.DataFrame(rejected_rows).to_csv(rej_path, index=False)

        exported_feeds = {}
        if export_feeds and not combined.empty:
            latest = combined.sort_values("recorded_at").groupby(["product_id", "platform_id"]).last().reset_index()
            exported_feeds = {
                k: str(v)
                for k, v in export_collector_feeds(
                    source_df=latest, pincode=default_pincode, default_source=default_source
                ).items()
            }

        return {
            "accepted": len(accepted_rows),
            "rejected": len(rejected_rows),
            "total_genuine_history_rows": len(combined),
            "exported_feeds": exported_feeds,
            "rejected_details": rejected_rows,
        }


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest genuine manual/authorized SmartCart AI observations")
    parser.add_argument("--csv", required=True, help="Path to CSV containing genuine price observations")
    parser.add_argument("--source", choices=["manual", "authorized"], default="manual")
    parser.add_argument("--pincode", default="302017")
    args = parser.parse_args()

    res = GenuinePriceIngestor().ingest_csv(
        Path(args.csv), default_source=args.source, default_pincode=args.pincode
    )
    print(f"Accepted: {res['accepted']} | Rejected: {res['rejected']} | Genuine History Total: {res['total_genuine_history_rows']}")


if __name__ == "__main__":
    main()
