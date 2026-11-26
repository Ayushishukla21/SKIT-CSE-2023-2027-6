"""Fake Discount and Artificial Price Hike Detection Module for SmartCart AI.

Role: Ayushi Shukla (23ESKCS039) - AI Lead, ML Prediction, Smart Recommendations & Budget Planning
SRS Section 3.0 & Process 4.0: Predict Price Trends & Detect Fake Discounts

Capabilities:
1. Detect deceptive discount marketing where quick-commerce stores inflate MRP or reference prices.
2. Compare claimed promotional prices against 30-day historical moving averages and medians.
3. Classify promotions into GENUINE_DEAL, NORMAL_PRICE, FAKE_DISCOUNT, or PRICE_HIKE_DISGUISED_AS_SALE.
4. Calculate a quantitative Fake Discount Risk Score (0-100%).
5. Export audit results to data/processed/discount_verifications.csv.
"""

from __future__ import annotations

import logging
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional
import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

DATA_DIR = BASE_DIR / "data"
PROCESSED_DIR = DATA_DIR / "processed"

HISTORICAL_CLEAN_CSV = PROCESSED_DIR / "historical_prices_clean.csv"
PROCESSED_PRICES_CSV = PROCESSED_DIR / "processed_prices.csv"
DISCOUNT_VERIFICATIONS_CSV = PROCESSED_DIR / "discount_verifications.csv"

# Canonical Catalog Definitions
PRODUCT_CATALOG: Dict[int, Dict[str, Any]] = {
    1: {"name": "Amul Taaza Milk", "brand": "Amul", "category": "Dairy", "standard_mrp": 72.0},
    2: {"name": "Aashirvaad Atta", "brand": "Aashirvaad", "category": "Staples", "standard_mrp": 285.0},
    3: {"name": "Tata Salt", "brand": "Tata", "category": "Staples", "standard_mrp": 32.0},
    4: {"name": "Tata Tea", "brand": "Tata", "category": "Beverages", "standard_mrp": 155.0},
    5: {"name": "Maggi 2-Minute Noodles", "brand": "Nestle", "category": "Packaged Food", "standard_mrp": 16.0},
    6: {"name": "Parle-G Biscuits", "brand": "Parle", "category": "Snacks", "standard_mrp": 25.0},
}

PLATFORM_CATALOG: Dict[int, str] = {
    1: "Blinkit",
    2: "Zepto",
    3: "Instamart",
    4: "Flipkart Minutes",
}


class FakeDiscountDetector:
    """Verifies promotional claims against historical price baselines to protect consumers from deceptive pricing."""

    STATUS_GENUINE_DEAL = "GENUINE_DEAL"
    STATUS_NORMAL_PRICE = "NORMAL_PRICE"
    STATUS_FAKE_DISCOUNT = "FAKE_DISCOUNT"
    STATUS_PRICE_HIKE = "PRICE_HIKE_DISGUISED_AS_SALE"

    def __init__(
        self,
        historical_df: Optional[pd.DataFrame] = None,
        snapshot_df: Optional[pd.DataFrame] = None,
    ) -> None:
        """Initialize detector with historical series and current price snapshot."""
        if historical_df is not None:
            self.historical_df = historical_df.copy()
        elif HISTORICAL_CLEAN_CSV.exists():
            self.historical_df = pd.read_csv(HISTORICAL_CLEAN_CSV)
        else:
            self.historical_df = pd.DataFrame()

        if snapshot_df is not None:
            self.snapshot_df = snapshot_df.copy()
        elif PROCESSED_PRICES_CSV.exists():
            self.snapshot_df = pd.read_csv(PROCESSED_PRICES_CSV)
        elif not self.historical_df.empty:
            sorted_hist = self.historical_df.sort_values("recorded_at")
            self.snapshot_df = sorted_hist.groupby(["product_id", "platform_id"]).last().reset_index()
        else:
            self.snapshot_df = pd.DataFrame()

    def _validate_inputs(self, product_id: int, platform_id: int, offered_price: float) -> None:
        """Validate input types and values."""
        if not isinstance(product_id, (int, np.integer)) or product_id not in PRODUCT_CATALOG:
            raise ValueError(f"Invalid product_id: {product_id}. Valid IDs: {list(PRODUCT_CATALOG.keys())}")
        if not isinstance(platform_id, (int, np.integer)) or platform_id not in PLATFORM_CATALOG:
            raise ValueError(f"Invalid platform_id: {platform_id}. Valid IDs: {list(PLATFORM_CATALOG.keys())}")
        if not isinstance(offered_price, (int, float, np.number)) or offered_price <= 0 or np.isnan(offered_price):
            raise ValueError(f"offered_price must be a positive number, got: {offered_price}")

    def verify_discount(
        self,
        product_id: int,
        platform_id: int,
        offered_price: float,
        claimed_mrp: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Verify whether an offered price and claimed discount are genuine or artificial."""
        self._validate_inputs(product_id, platform_id, offered_price)
        prod_meta = PRODUCT_CATALOG[product_id]
        plat_name = PLATFORM_CATALOG[platform_id]

        # Use canonical standard MRP if claimed_mrp is not provided
        base_mrp = float(claimed_mrp) if claimed_mrp and claimed_mrp > 0 else prod_meta["standard_mrp"]
        if base_mrp < offered_price:
            base_mrp = round(offered_price * 1.10, 2)

        # Retrieve historical prices for product & platform
        hist_sub = self.historical_df[
            (self.historical_df["product_id"] == product_id)
            & (self.historical_df["platform_id"] == platform_id)
        ]
        avail_mask = hist_sub["available"].astype(str).str.lower().isin(["true", "1", "yes"])
        valid_prices = hist_sub.loc[avail_mask, "price"].dropna().astype(float)

        if len(valid_prices) >= 2:
            hist_mean = round(float(valid_prices.mean()), 2)
            hist_min = round(float(valid_prices.min()), 2)
            hist_max = round(float(valid_prices.max()), 2)
            hist_median = round(float(valid_prices.median()), 2)
        else:
            hist_mean = offered_price
            hist_min = offered_price
            hist_max = offered_price
            hist_median = offered_price

        # Calculate metrics
        claimed_discount_inr = round(max(0.0, base_mrp - offered_price), 2)
        claimed_discount_pct = round((claimed_discount_inr / base_mrp) * 100, 2) if base_mrp > 0 else 0.0

        real_saving_vs_mean_inr = round(hist_mean - offered_price, 2)
        real_saving_vs_mean_pct = round((real_saving_vs_mean_inr / hist_mean) * 100, 2) if hist_mean > 0 else 0.0

        # Classification logic & risk score
        risk_score = 0.0
        if real_saving_vs_mean_pct <= -5.0:
            status = self.STATUS_PRICE_HIKE
            risk_score = 95.0
            verdict = (
                f"Artificial Markup Alert! Price on {plat_name} is actually {abs(real_saving_vs_mean_pct):.1f}% "
                f"HIGHER than its 30-day historical average (INR {hist_mean:.2f}), despite claimed discount."
            )
        elif claimed_discount_pct >= 8.0 and real_saving_vs_mean_pct <= 0.0:
            status = self.STATUS_FAKE_DISCOUNT
            risk_score = 80.0
            verdict = (
                f"Deceptive Discount Detected! Claimed {claimed_discount_pct:.1f}% discount against MRP "
                f"(INR {base_mrp:.2f}), but price (INR {offered_price:.2f}) provides zero savings compared "
                f"to historical normal (INR {hist_mean:.2f})."
            )
        elif real_saving_vs_mean_pct >= 3.0:
            status = self.STATUS_GENUINE_DEAL
            risk_score = 10.0
            verdict = (
                f"Verified Genuine Deal! Offered price (INR {offered_price:.2f}) is genuinely "
                f"{real_saving_vs_mean_pct:.1f}% cheaper than historical average (INR {hist_mean:.2f})."
            )
        else:
            status = self.STATUS_NORMAL_PRICE
            risk_score = 30.0
            verdict = (
                f"Normal Market Price. Price (INR {offered_price:.2f}) aligns with historical "
                f"average (INR {hist_mean:.2f})."
            )

        return {
            "product_id": product_id,
            "product_name": prod_meta["name"],
            "platform_id": platform_id,
            "platform": plat_name,
            "offered_price": round(offered_price, 2),
            "reference_mrp": round(base_mrp, 2),
            "claimed_discount_pct": claimed_discount_pct,
            "historical_mean_price": hist_mean,
            "historical_min_price": hist_min,
            "historical_max_price": hist_max,
            "real_saving_vs_mean_inr": real_saving_vs_mean_inr,
            "real_saving_vs_mean_pct": real_saving_vs_mean_pct,
            "discount_status": status,
            "fake_discount_risk_score": risk_score,
            "is_fake_discount": status in [self.STATUS_FAKE_DISCOUNT, self.STATUS_PRICE_HIKE],
            "verdict": verdict,
        }

    def audit_all_current_prices(
        self, output_path: Optional[Path] = None
    ) -> pd.DataFrame:
        """Audit all current platform price observations for deceptive discounts."""
        results: List[Dict[str, Any]] = []

        if self.snapshot_df.empty:
            return pd.DataFrame()

        snap = self.snapshot_df.copy()
        is_avail = snap["available"].astype(str).str.lower().isin(["true", "1", "yes"])
        valid_snap = snap[is_avail & snap["price"].notna() & (snap["price"] > 0)].copy()

        for _, row in valid_snap.iterrows():
            p_id = int(row["product_id"])
            plat_id = int(row["platform_id"])
            price = float(row["price"])

            res = self.verify_discount(p_id, plat_id, price)
            results.append({
                "product_id": res["product_id"],
                "product_name": res["product_name"],
                "platform": res["platform"],
                "offered_price": res["offered_price"],
                "reference_mrp": res["reference_mrp"],
                "claimed_discount_pct": res["claimed_discount_pct"],
                "historical_mean_price": res["historical_mean_price"],
                "real_saving_vs_mean_pct": res["real_saving_vs_mean_pct"],
                "discount_status": res["discount_status"],
                "risk_score": res["fake_discount_risk_score"],
                "is_fake": res["is_fake_discount"],
                "verdict": res["verdict"],
            })

        df = pd.DataFrame(results)
        save_path = output_path or DISCOUNT_VERIFICATIONS_CSV
        save_path.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(save_path, index=False)
        logger.info(f"Saved {len(df)} discount audit records to {save_path}")
        return df


# Functional Helper APIs
def verify_discount(
    product_id: int,
    platform_id: int,
    offered_price: float,
    claimed_mrp: Optional[float] = None,
) -> Dict[str, Any]:
    """Helper function to verify discount authenticity."""
    detector = FakeDiscountDetector()
    return detector.verify_discount(product_id, platform_id, offered_price, claimed_mrp)


def audit_discounts() -> pd.DataFrame:
    """Helper function to audit all active platform prices."""
    detector = FakeDiscountDetector()
    return detector.audit_all_current_prices()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print("=" * 65)
    print("SmartCart AI: Fake Discount Detector (Ayushi Shukla - 23ESKCS039)")
    print("=" * 65)

    detector = FakeDiscountDetector()
    audit_df = detector.audit_all_current_prices()
    print(f"\nAudited {len(audit_df)} price observations:")
    for _, r in audit_df.iterrows():
        print(f" * [{r['product_name']} @ {r['platform']}] -> {r['discount_status']} (Risk: {r['risk_score']}%)")

    # Test simulated deceptive discount
    print("\nSimulating deceptive promotion test:")
    fake_test = detector.verify_discount(
        product_id=1, platform_id=1, offered_price=71.0, claimed_mrp=85.0
    )
    print(f"Status: {fake_test['discount_status']} | Risk Score: {fake_test['fake_discount_risk_score']}%")
    print(f"Verdict: {fake_test['verdict']}")
