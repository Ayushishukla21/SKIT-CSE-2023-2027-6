"""Offer & Coupon Impact Evaluator for SmartCart AI.

Role: Ayushi Shukla (23ESKCS039) - AI Lead, ML Prediction, Smart Recommendations & Budget Planning
SRS Stage 4 (Decision Engine) & Chapter 2.1 (Objectives 1 & 4)
Contract Alignment: docs/API_CONTRACT.md Section 2.2 (price is already final selling price, offer included).

Capabilities:
1. Read active platform offers from data/processed/processed_offers.csv.
2. Reconstruct pre-offer price (final_selling_price + discount_amount) without double-discounting.
3. Determine whether active platform discounts make the platform cheapest or tied for cheapest.
4. Evaluate platform-level cart coupon rules (e.g., threshold flat discounts).
5. Export offer analytics to data/processed/offer_analysis.csv.
"""

from __future__ import annotations

import logging
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional
import pandas as pd

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

DATA_DIR = BASE_DIR / "data"
PROCESSED_DIR = DATA_DIR / "processed"
PROCESSED_OFFERS_CSV = PROCESSED_DIR / "processed_offers.csv"
PROCESSED_PRICES_CSV = PROCESSED_DIR / "processed_prices.csv"
OFFER_ANALYSIS_CSV = PROCESSED_DIR / "offer_analysis.csv"

PRODUCT_NAMES: Dict[int, str] = {
    1: "Amul Taaza Milk",
    2: "Aashirvaad Atta",
    3: "Tata Salt",
    4: "Tata Tea",
    5: "Maggi 2-Minute Noodles",
    6: "Parle-G Biscuits",
}

PLATFORM_NAMES: Dict[int, str] = {
    1: "Blinkit",
    2: "Zepto",
    3: "Instamart",
    4: "Flipkart Minutes",
}

# Standard platform promotional coupon rules (simulated demo coupon policies)
PLATFORM_COUPONS: Dict[int, Dict[str, Any]] = {
    1: {"code": "BLINKIT20", "min_order": 399.0, "discount": 20.0, "description": "Flat INR 20 off on orders >= INR 399"},
    2: {"code": "ZEPTO25", "min_order": 499.0, "discount": 25.0, "description": "Flat INR 25 off on orders >= INR 499"},
    3: {"code": "INSTA30", "min_order": 599.0, "discount": 30.0, "description": "Flat INR 30 off on orders >= INR 599"},
    4: {"code": "FMINUTES15", "min_order": 299.0, "discount": 15.0, "description": "Flat INR 15 off on orders >= INR 299"},
}


class OfferEvaluator:
    """Evaluates product-level offers and cart-level coupon opportunities."""

    def __init__(
        self,
        offers_df: Optional[pd.DataFrame] = None,
        prices_df: Optional[pd.DataFrame] = None,
    ) -> None:
        if offers_df is not None:
            self.offers_df = offers_df.copy()
        elif PROCESSED_OFFERS_CSV.exists():
            self.offers_df = pd.read_csv(PROCESSED_OFFERS_CSV)
        else:
            self.offers_df = pd.DataFrame(
                columns=["id", "product_id", "platform_id", "title", "description", "discount_amount", "is_active"]
            )

        if prices_df is not None:
            self.prices_df = prices_df.copy()
        elif PROCESSED_PRICES_CSV.exists():
            self.prices_df = pd.read_csv(PROCESSED_PRICES_CSV)
        else:
            self.prices_df = pd.DataFrame()

    def get_active_offers(self, product_id: Optional[int] = None) -> List[Dict[str, Any]]:
        """Return active offers with contract-compliant pricing semantics."""
        if self.offers_df.empty:
            return []

        df = self.offers_df.copy()
        active_mask = df["is_active"].astype(str).str.lower().isin(["true", "1", "yes"])
        df = df[active_mask]

        if product_id is not None:
            if product_id not in PRODUCT_NAMES:
                raise ValueError(f"Unknown product_id: {product_id}")
            df = df[df["product_id"] == product_id]

        results: List[Dict[str, Any]] = []
        for _, row in df.iterrows():
            p_id = int(row["product_id"])
            plat_id = int(row["platform_id"])
            disc_amt = float(row["discount_amount"]) if pd.notna(row.get("discount_amount")) else 0.0

            # Per API_CONTRACT.md 2.2: prices.csv `price` is ALREADY the final selling price (offer included)
            final_selling_price = None
            if not self.prices_df.empty:
                match = self.prices_df[
                    (self.prices_df["product_id"] == p_id)
                    & (self.prices_df["platform_id"] == plat_id)
                ]
                if not match.empty and pd.notna(match.iloc[0].get("price")):
                    final_selling_price = round(float(match.iloc[0]["price"]), 2)

            pre_offer_price = (
                round(final_selling_price + disc_amt, 2) if final_selling_price is not None else None
            )
            offer_pct = (
                round((disc_amt / pre_offer_price) * 100, 2)
                if pre_offer_price and pre_offer_price > 0
                else 0.0
            )

            results.append({
                "offer_id": int(row["id"]) if pd.notna(row.get("id")) else None,
                "product_id": p_id,
                "product_name": PRODUCT_NAMES.get(p_id, f"Product {p_id}"),
                "platform_id": plat_id,
                "platform": PLATFORM_NAMES.get(plat_id, f"Platform {plat_id}"),
                "title": str(row.get("title", "")),
                "discount_amount": round(disc_amt, 2),
                "final_selling_price": final_selling_price,
                "pre_offer_price": pre_offer_price,
                "offer_savings_pct": offer_pct,
            })

        return results

    def evaluate_coupon_for_cart(self, platform_id: int, cart_subtotal: float) -> Dict[str, Any]:
        """Determine applicable cart coupon and net savings for a given platform and subtotal."""
        if platform_id not in PLATFORM_NAMES:
            raise ValueError(f"Invalid platform_id: {platform_id}")
        if cart_subtotal < 0:
            raise ValueError("cart_subtotal cannot be negative")

        coupon = PLATFORM_COUPONS[platform_id]
        min_order = coupon["min_order"]
        discount = coupon["discount"]
        eligible = cart_subtotal >= min_order
        gap_to_unlock = 0.0 if eligible else round(min_order - cart_subtotal, 2)
        net_after_coupon = round(cart_subtotal - discount, 2) if eligible else round(cart_subtotal, 2)

        return {
            "platform_id": platform_id,
            "platform": PLATFORM_NAMES[platform_id],
            "coupon_code": coupon["code"],
            "min_order_inr": min_order,
            "coupon_discount_inr": discount,
            "eligible": eligible,
            "applied_discount_inr": discount if eligible else 0.0,
            "gap_to_unlock_inr": gap_to_unlock,
            "net_after_coupon_inr": net_after_coupon,
            "message": (
                f"Coupon {coupon['code']} applied! Saved INR {discount:.2f}."
                if eligible
                else f"Add INR {gap_to_unlock:.2f} more to unlock {coupon['code']} (INR {discount:.2f} off)."
            ),
        }

    def analyze_product_offers(self, output_path: Optional[Path] = None) -> pd.DataFrame:
        """Analyze how active offers affect cheapest-platform outcomes across the catalog."""
        active = self.get_active_offers()
        rows: List[Dict[str, Any]] = []

        for item in active:
            p_id = item["product_id"]
            plat_id = item["platform_id"]

            # Find lowest competitor price across other platforms
            competitor_prices = []
            if not self.prices_df.empty:
                p_df = self.prices_df[self.prices_df["product_id"] == p_id]
                is_avail = p_df["available"].astype(str).str.lower().isin(["true", "1", "yes"])
                valid = p_df[is_avail & p_df["price"].notna() & (p_df["price"] > 0)]
                for _, pr in valid.iterrows():
                    if int(pr["platform_id"]) != plat_id:
                        competitor_prices.append(float(pr["price"]))

            best_competitor = round(min(competitor_prices), 2) if competitor_prices else None
            final_price = item["final_selling_price"]
            pre_offer = item["pre_offer_price"]

            is_cheapest_or_tied = (
                final_price is not None
                and best_competitor is not None
                and final_price <= best_competitor
            )
            offer_enabled_win = bool(
                is_cheapest_or_tied
                and pre_offer is not None
                and best_competitor is not None
                and pre_offer > best_competitor
            )

            rows.append({
                "product_id": p_id,
                "product_name": item["product_name"],
                "platform_id": plat_id,
                "platform": item["platform"],
                "offer_title": item["title"],
                "discount_amount_inr": item["discount_amount"],
                "pre_offer_price_inr": pre_offer,
                "final_selling_price_inr": final_price,
                "offer_savings_pct": item["offer_savings_pct"],
                "best_competitor_price_inr": best_competitor,
                "is_cheapest_or_tied": is_cheapest_or_tied,
                "offer_enabled_win": offer_enabled_win,
            })

        df = pd.DataFrame(rows)
        save_path = output_path or OFFER_ANALYSIS_CSV
        save_path.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(save_path, index=False)
        logger.info(f"Saved {len(df)} offer analysis rows to {save_path}")
        return df


def analyze_offers() -> pd.DataFrame:
    """Helper function to run offer analysis and export CSV."""
    evaluator = OfferEvaluator()
    return evaluator.analyze_product_offers()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print("=" * 65)
    print("SmartCart AI: Offer & Coupon Evaluator (Ayushi Shukla - 23ESKCS039)")
    print("=" * 65)
    ev = OfferEvaluator()
    df = ev.analyze_product_offers()
    print(f"\nActive offers analyzed: {len(df)}")
    if not df.empty:
        print(df.to_string(index=False))
