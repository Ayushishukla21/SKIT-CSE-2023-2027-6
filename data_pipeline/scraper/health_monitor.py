"""Scraper Health, Selector Drift & Price Anomaly Monitor for SmartCart AI.

Role: Ayushi Shukla (23ESKCS039) - Data Engineering & Web Scraping Module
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
SCRAPED_LATEST_CSV = PROCESSED_DIR / "scraped_prices_latest.csv"
HISTORICAL_CLEAN_CSV = PROCESSED_DIR / "historical_prices_clean.csv"
HEALTH_REPORT_JSON = PROCESSED_DIR / "scraper_health_report.json"

EXPECTED_COMBINATIONS = 24  # 6 products x 4 platforms


class ScraperHealthMonitor:
    """Audits scraped batches for coverage gaps, selector drift, and anomalous price spikes."""

    def __init__(
        self,
        anomaly_pct_threshold: float = 20.0,
        min_coverage_pct: float = 80.0,
    ) -> None:
        self.anomaly_pct_threshold = float(anomaly_pct_threshold)
        self.min_coverage_pct = float(min_coverage_pct)

    def evaluate(
        self,
        scraped_df: Optional[pd.DataFrame] = None,
        baseline_df: Optional[pd.DataFrame] = None,
        export_path: Optional[Path] = None,
    ) -> Dict[str, Any]:
        """Compute coverage, missing pairs, availability stats, and price drift anomalies."""
        if scraped_df is None:
            if not SCRAPED_LATEST_CSV.exists():
                raise FileNotFoundError(f"{SCRAPED_LATEST_CSV} not found.")
            scraped_df = pd.read_csv(SCRAPED_LATEST_CSV)

        if baseline_df is None and HISTORICAL_CLEAN_CSV.exists():
            baseline_df = pd.read_csv(HISTORICAL_CLEAN_CSV)

        observed_pairs = {
            (int(r["product_id"]), int(r["platform_id"]))
            for _, r in scraped_df.iterrows()
        }
        missing_pairs = [
            {"product_id": pid, "platform_id": plat_id}
            for pid in range(1, 7)
            for plat_id in range(1, 5)
            if (pid, plat_id) not in observed_pairs
        ]

        coverage_pct = round((len(observed_pairs) / EXPECTED_COMBINATIONS) * 100, 1)

        avail_mask = scraped_df["available"].astype(str).str.lower().isin(["true", "1", "yes"])
        available_count = int(avail_mask.sum())
        unavailable_count = int((~avail_mask).sum())

        # Check anomalous price drift relative to historical baselines
        anomalies: List[Dict[str, Any]] = []
        if baseline_df is not None and not baseline_df.empty:
            b_avail = baseline_df[
                baseline_df["available"].astype(str).str.lower().isin(["true", "1", "yes"])
            ]
            baseline_means = (
                b_avail.groupby(["product_id", "platform_id"])["price"].mean().to_dict()
            )
            for _, row in scraped_df[avail_mask].iterrows():
                pid = int(row["product_id"])
                plat_id = int(row["platform_id"])
                cur_price = float(row["price"]) if pd.notna(row.get("price")) else None
                base_mean = baseline_means.get((pid, plat_id))
                if cur_price is not None and base_mean and base_mean > 0:
                    drift_pct = round(((cur_price - base_mean) / base_mean) * 100, 2)
                    if abs(drift_pct) >= self.anomaly_pct_threshold:
                        anomalies.append({
                            "product_id": pid,
                            "product_name": row.get("product_name"),
                            "platform_id": plat_id,
                            "platform": row.get("platform"),
                            "scraped_price": round(cur_price, 2),
                            "baseline_mean": round(float(base_mean), 2),
                            "drift_pct": drift_pct,
                        })

        warnings: List[str] = []
        if coverage_pct < self.min_coverage_pct:
            warnings.append(
                f"Selector coverage dropped to {coverage_pct}% (< {self.min_coverage_pct}%)"
            )
        if anomalies:
            warnings.append(
                f"Detected {len(anomalies)} anomalous price deviations >= {self.anomaly_pct_threshold}%"
            )

        status = "HEALTHY" if not warnings else "WARNING"
        report = {
            "status": status,
            "observed_combinations": len(observed_pairs),
            "expected_combinations": EXPECTED_COMBINATIONS,
            "coverage_pct": coverage_pct,
            "available_count": available_count,
            "unavailable_count": unavailable_count,
            "missing_pairs": missing_pairs,
            "anomalies_count": len(anomalies),
            "anomalies": anomalies,
            "warnings": warnings,
        }

        out_path = export_path or HEALTH_REPORT_JSON
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)
        logger.info(f"Scraper health check: {status} ({coverage_pct}% coverage, {len(anomalies)} anomalies)")
        return report
