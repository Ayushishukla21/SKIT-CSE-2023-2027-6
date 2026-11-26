"""Personalized and Healthier Grocery Recommendation Engine for SmartCart AI.

Role: Ayushi Shukla (23ESKCS039) - AI Lead, ML Prediction, Smart Recommendations & Budget Planning
SRS Chapter 2 (Literature Review: Personalized Healthy Grocery Recommendations) & Chapter 5

Capabilities:
1. Provide personalized healthy alternative product recommendations (e.g. low-sodium, whole wheat).
2. Recommend cost-effective substitutes in the same category with lower cost per unit.
3. Support consumer preference profiles (BUDGET_CONSCIOUS, BALANCED, HEALTH_FIRST).
4. Calculate potential basket-level health and savings scores.
5. Export alternative mappings to data/processed/personalized_alternatives.csv.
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
ALTERNATIVES_CSV = PROCESSED_DIR / "personalized_alternatives.csv"

# Catalog with nutritional & health metadata
EXTENDED_CATALOG: Dict[int, Dict[str, Any]] = {
    1: {
        "name": "Amul Taaza Milk",
        "brand": "Amul",
        "category": "Dairy",
        "standard_quantity": 1.0,
        "unit": "L",
        "health_score": 8.0,  # Scale 1-10
        "health_tag": "Standard Toned Milk",
        "alternatives": [
            {"name": "Amul Cow Milk / Low Fat", "type": "HEALTHIER_SWAP", "health_benefit": "Lower saturated fat, easier digestion", "price_multiplier": 0.98},
            {"name": "Mother Dairy Toned Milk", "type": "BUDGET_ALTERNATIVE", "health_benefit": "Identical nutritional profile", "price_multiplier": 0.96},
        ],
    },
    2: {
        "name": "Aashirvaad Atta",
        "brand": "Aashirvaad",
        "category": "Staples",
        "standard_quantity": 5.0,
        "unit": "kg",
        "health_score": 7.5,
        "health_tag": "Whole Wheat Flour",
        "alternatives": [
            {"name": "Aashirvaad Multigrain Atta", "type": "HEALTHIER_SWAP", "health_benefit": "Higher dietary fibre (chana, oat, soya)", "price_multiplier": 1.15},
            {"name": "Fortune Chakki Fresh Atta", "type": "BUDGET_ALTERNATIVE", "health_benefit": "High fiber 100% whole wheat at lower price", "price_multiplier": 0.92},
        ],
    },
    3: {
        "name": "Tata Salt",
        "brand": "Tata",
        "category": "Staples",
        "standard_quantity": 1.0,
        "unit": "kg",
        "health_score": 6.5,
        "health_tag": "Vacuum Evaporated Iodised Salt",
        "alternatives": [
            {"name": "Tata Salt Lite (15% Low Sodium)", "type": "HEALTHIER_SWAP", "health_benefit": "15% less sodium for blood pressure management", "price_multiplier": 1.30},
            {"name": "Aashirvaad Iodized Salt", "type": "BUDGET_ALTERNATIVE", "health_benefit": "Equivalent iodine fortification", "price_multiplier": 0.90},
        ],
    },
    4: {
        "name": "Tata Tea",
        "brand": "Tata",
        "category": "Beverages",
        "standard_quantity": 250.0,
        "unit": "g",
        "health_score": 7.0,
        "health_tag": "Black Tea",
        "alternatives": [
            {"name": "Tata Tea Gold (Natural Green Tea Blend)", "type": "HEALTHIER_SWAP", "health_benefit": "Rich in natural tea flavonoids and antioxidants", "price_multiplier": 1.20},
            {"name": "Wagh Bakri Leaf Tea", "type": "BUDGET_ALTERNATIVE", "health_benefit": "Strong aroma, lower cost per brew", "price_multiplier": 0.95},
        ],
    },
    5: {
        "name": "Maggi 2-Minute Noodles",
        "brand": "Nestle",
        "category": "Packaged Food",
        "standard_quantity": 70.0,
        "unit": "g",
        "health_score": 4.0,
        "health_tag": "Instant Fried Noodles",
        "alternatives": [
            {"name": "Maggi Nutri-Licious Atta / Oats Noodles", "type": "HEALTHIER_SWAP", "health_benefit": "Baked whole grain, high fibre, lower sodium", "price_multiplier": 1.35},
            {"name": "Yippee Power Up Noodles", "type": "BUDGET_ALTERNATIVE", "health_benefit": "Vegetable infused wheat noodle alternative", "price_multiplier": 0.93},
        ],
    },
    6: {
        "name": "Parle-G Biscuits",
        "brand": "Parle",
        "category": "Snacks",
        "standard_quantity": 250.0,
        "unit": "g",
        "health_score": 5.0,
        "health_tag": "Glucose Biscuits",
        "alternatives": [
            {"name": "NutriChoice Digestive / Oats Biscuits", "type": "HEALTHIER_SWAP", "health_benefit": "Zero trans-fat, high dietary fibre, low sugar", "price_multiplier": 1.40},
            {"name": "Sunfeast Glucose Biscuits", "type": "BUDGET_ALTERNATIVE", "health_benefit": "Identical energy formulation at value pricing", "price_multiplier": 0.90},
        ],
    },
}


class PersonalizedRecommendationEngine:
    """Provides tailored healthy and budget substitutions based on consumer goals."""

    PROFILE_BUDGET_CONSCIOUS = "BUDGET_CONSCIOUS"
    PROFILE_HEALTH_FIRST = "HEALTH_FIRST"
    PROFILE_BALANCED = "BALANCED"

    def __init__(self) -> None:
        pass

    def get_alternatives_for_product(
        self, product_id: int, base_price: float, profile: str = PROFILE_BALANCED
    ) -> List[Dict[str, Any]]:
        """Generate tailored alternative suggestions for a product based on user profile."""
        if product_id not in EXTENDED_CATALOG:
            raise ValueError(f"Unknown product_id {product_id}. Valid IDs: {list(EXTENDED_CATALOG.keys())}")
        if base_price <= 0:
            raise ValueError(f"base_price must be positive, got {base_price}")

        valid_profiles = [self.PROFILE_BUDGET_CONSCIOUS, self.PROFILE_HEALTH_FIRST, self.PROFILE_BALANCED]
        if profile not in valid_profiles:
            raise ValueError(f"Invalid profile: {profile}. Must be one of {valid_profiles}")

        prod = EXTENDED_CATALOG[product_id]
        recommendations: List[Dict[str, Any]] = []

        for alt in prod["alternatives"]:
            alt_price = round(base_price * alt["price_multiplier"], 2)
            price_diff = round(alt_price - base_price, 2)
            savings_pct = round(-((price_diff) / base_price) * 100, 2)

            # Match user preference profile
            if profile == self.PROFILE_BUDGET_CONSCIOUS and alt["type"] != "BUDGET_ALTERNATIVE":
                continue
            if profile == self.PROFILE_HEALTH_FIRST and alt["type"] != "HEALTHIER_SWAP":
                continue

            recommendations.append({
                "original_product_id": product_id,
                "original_product_name": prod["name"],
                "original_price": round(base_price, 2),
                "alternative_name": alt["name"],
                "recommendation_type": alt["type"],
                "health_benefit": alt["health_benefit"],
                "estimated_price": alt_price,
                "price_difference_inr": price_diff,
                "savings_pct": savings_pct if savings_pct > 0 else 0.0,
                "user_profile": profile,
            })

        return recommendations

    def generate_alternatives_catalog(
        self, output_path: Optional[Path] = None
    ) -> pd.DataFrame:
        """Export comprehensive alternative recommendations across all products."""
        # Use baseline demo prices for products
        baseline_prices = {1: 68.0, 2: 265.0, 3: 28.0, 4: 145.0, 5: 14.0, 6: 22.0}
        rows: List[Dict[str, Any]] = []

        for p_id in EXTENDED_CATALOG:
            p_price = baseline_prices[p_id]
            alts = self.get_alternatives_for_product(p_id, p_price, profile=self.PROFILE_BALANCED)
            for a in alts:
                rows.append({
                    "product_id": a["original_product_id"],
                    "product_name": a["original_product_name"],
                    "category": EXTENDED_CATALOG[p_id]["category"],
                    "alternative_product": a["alternative_name"],
                    "recommendation_type": a["recommendation_type"],
                    "health_benefit": a["health_benefit"],
                    "estimated_price": a["estimated_price"],
                    "price_diff_inr": a["price_difference_inr"],
                })

        df = pd.DataFrame(rows)
        save_path = output_path or ALTERNATIVES_CSV
        save_path.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(save_path, index=False)
        logger.info(f"Saved {len(df)} alternative suggestions to {save_path}")
        return df


# Functional Helper APIs
def get_personalized_alternatives(
    product_id: int, base_price: float, profile: str = "BALANCED"
) -> List[Dict[str, Any]]:
    """Helper function to get product alternatives."""
    engine = PersonalizedRecommendationEngine()
    return engine.get_alternatives_for_product(product_id, base_price, profile)


def generate_alternatives_report() -> pd.DataFrame:
    """Helper function to export all personalized alternatives."""
    engine = PersonalizedRecommendationEngine()
    return engine.generate_alternatives_catalog()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print("=" * 65)
    print("SmartCart AI: Personalized & Healthier Recommendation Engine")
    print("=" * 65)

    engine = PersonalizedRecommendationEngine()
    df = engine.generate_alternatives_catalog()
    print(f"\nGenerated {len(df)} tailored alternative items:")
    for _, r in df.iterrows():
        print(f" * [{r['product_name']}] -> ({r['recommendation_type']}) {r['alternative_product']} (Est. INR {r['estimated_price']})")
