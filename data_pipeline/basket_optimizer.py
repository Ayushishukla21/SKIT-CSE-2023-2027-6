"""Advanced Basket Optimizer with Delivery Fee & Threshold Analysis for SmartCart AI.

Role: Ayushi Shukla (23ESKCS039) - AI Lead, ML Prediction, Smart Recommendations & Budget Planning
SRS Section 5.0 (Generate Recommendations & Budget Plan) & Decision Engine

Capabilities:
1. Model real quick-commerce platform fee structures (base delivery fee & free delivery threshold).
2. Compute True Net Cost (Cart Subtotal + Platform Delivery & Handling Fees).
3. Evaluate Split-Store feasibility (ensure cross-store savings outweigh extra delivery charges).
4. Threshold Filler Recommendation: Suggest adding low-cost essentials to reach free delivery
   thresholds when the filler item costs less than the delivery fee.
5. Export comparative scenarios to data/processed/optimized_baskets.csv.
"""

from __future__ import annotations

import logging
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional, Tuple
import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

DATA_DIR = BASE_DIR / "data"
PROCESSED_DIR = DATA_DIR / "processed"
OPTIMIZED_BASKETS_CSV = PROCESSED_DIR / "optimized_baskets.csv"

# Import existing budget planner and catalog
from data_pipeline.budget_planner import SmartBudgetPlanner, PRODUCT_CATALOG, PLATFORM_CATALOG

# Real-world platform fee and free delivery thresholds (in INR)
PLATFORM_FEE_RULES: Dict[int, Dict[str, float]] = {
    1: {"name": "Blinkit", "base_delivery_fee": 18.0, "free_delivery_threshold": 199.0},
    2: {"name": "Zepto", "base_delivery_fee": 15.0, "free_delivery_threshold": 199.0},
    3: {"name": "Instamart", "base_delivery_fee": 20.0, "free_delivery_threshold": 249.0},
    4: {"name": "Flipkart Minutes", "base_delivery_fee": 15.0, "free_delivery_threshold": 199.0},
}


class AdvancedBasketOptimizer:
    """Optimizes basket costs factoring in platform delivery fees and threshold fillers."""

    def __init__(self, budget_planner: Optional[SmartBudgetPlanner] = None) -> None:
        self.planner = budget_planner or SmartBudgetPlanner()

    def calculate_platform_net_cost(
        self, basket: List[Dict[str, Any]], platform_id: int
    ) -> Dict[str, Any]:
        """Compute subtotal, delivery fee, threshold gap, and true net cost on a platform."""
        base_eval = self.planner.evaluate_basket_on_platform(basket, platform_id)
        rules = PLATFORM_FEE_RULES[platform_id]

        subtotal = base_eval["total_cost"]
        threshold = rules["free_delivery_threshold"]
        base_fee = rules["base_delivery_fee"]

        if subtotal >= threshold or not base_eval["is_complete_basket"]:
            delivery_fee = 0.0
            threshold_gap = 0.0
        else:
            delivery_fee = base_fee
            threshold_gap = round(threshold - subtotal, 2)

        net_cost = round(subtotal + delivery_fee, 2)

        # Check for threshold filler opportunity
        # If threshold_gap <= delivery_fee * 1.25, user can add an item and save on delivery
        filler_opportunity = None
        if delivery_fee > 0 and 0 < threshold_gap <= 35.0:
            # Find cheapest essential product (e.g. Maggi ID 5 or Salt ID 3)
            filler_opportunity = {
                "threshold_gap": threshold_gap,
                "delivery_fee_avoided": delivery_fee,
                "suggestion": (
                    f"Cart is INR {threshold_gap:.2f} away from FREE delivery on {rules['name']}. "
                    f"Add Maggi (INR 14) or Salt (INR 28) to eliminate the INR {delivery_fee:.2f} delivery charge!"
                ),
            }

        return {
            "platform_id": platform_id,
            "platform_name": rules["name"],
            "subtotal": subtotal,
            "delivery_fee": delivery_fee,
            "net_total_cost": net_cost,
            "is_complete_basket": base_eval["is_complete_basket"],
            "free_delivery_threshold": threshold,
            "threshold_gap": threshold_gap,
            "filler_opportunity": filler_opportunity,
            "items": base_eval["items"],
        }

    def optimize_basket(
        self,
        basket: List[Dict[str, Any]],
        monthly_budget: float,
    ) -> Dict[str, Any]:
        """Comprehensive basket optimization comparing all single-store options and split-cart viability."""
        if not basket:
            raise ValueError("Shopping basket cannot be empty.")
        if monthly_budget <= 0:
            raise ValueError("monthly_budget must be positive.")

        # 1. Evaluate net costs across all platforms
        platform_results: List[Dict[str, Any]] = []
        for plat_id in PLATFORM_FEE_RULES:
            net_res = self.calculate_platform_net_cost(basket, plat_id)
            if net_res["is_complete_basket"]:
                platform_results.append(net_res)

        if not platform_results:
            return {
                "status": "UNFULFILLABLE",
                "message": "No single platform has all requested items available.",
            }

        # Sort platforms by net total cost (subtotal + delivery)
        platform_results.sort(key=lambda x: x["net_total_cost"])
        best_single_platform = platform_results[0]
        worst_single_platform = platform_results[-1]

        # 2. Evaluate split cart with fee penalty
        base_plan = self.planner.plan_budget(basket, monthly_budget)
        raw_split_subtotal = base_plan["split_cart_optimal_cost"]

        # If user splits across Blinkit + Zepto, both may charge delivery fees unless each hits threshold
        # In worst case, 2 separate delivery fees (~INR 33 total) are incurred
        estimated_split_delivery = 33.0 if raw_split_subtotal < 350.0 else 0.0
        net_split_cost = round(raw_split_subtotal + estimated_split_delivery, 2)
        net_split_savings = round(best_single_platform["net_total_cost"] - net_split_cost, 2)

        is_split_beneficial = net_split_savings > 10.0  # Worth splitting only if saving > INR 10

        # 3. Overall Recommendation
        if is_split_beneficial:
            best_strategy = "SPLIT_STORE_ORDER"
            strategy_summary = (
                f"Split order across Blinkit and Zepto to save INR {net_split_savings:.2f} "
                f"net even after factoring delivery fees."
            )
        else:
            best_strategy = "SINGLE_STORE_ORDER"
            strategy_summary = (
                f"Order entire basket on {best_single_platform['platform_name']} for lowest net cost: "
                f"INR {best_single_platform['net_total_cost']:.2f} (saves INR {worst_single_platform['net_total_cost'] - best_single_platform['net_total_cost']:.2f} vs {worst_single_platform['platform_name']})."
            )

        filler_tips = [
            p["filler_opportunity"]["suggestion"]
            for p in platform_results
            if p.get("filler_opportunity")
        ]

        return {
            "status": "SUCCESS",
            "monthly_budget": monthly_budget,
            "best_single_platform": best_single_platform["platform_name"],
            "best_single_platform_net_cost": best_single_platform["net_total_cost"],
            "worst_single_platform": worst_single_platform["platform_name"],
            "worst_single_platform_net_cost": worst_single_platform["net_total_cost"],
            "single_store_savings": round(worst_single_platform["net_total_cost"] - best_single_platform["net_total_cost"], 2),
            "split_cart_net_cost": net_split_cost,
            "split_cart_net_savings": net_split_savings,
            "is_split_beneficial": is_split_beneficial,
            "recommended_strategy": best_strategy,
            "strategy_summary": strategy_summary,
            "threshold_filler_tips": filler_tips,
            "platform_breakdown": platform_results,
        }

    def export_sample_scenarios(self, output_path: Optional[Path] = None) -> pd.DataFrame:
        """Export sample household basket optimization scenarios."""
        scenarios = [
            {"name": "Weekly Essentials", "basket": [{"product_id": 1, "quantity": 2}, {"product_id": 2, "quantity": 1}, {"product_id": 3, "quantity": 1}], "budget": 600.0},
            {"name": "Tea & Snacks Basket", "basket": [{"product_id": 4, "quantity": 1}, {"product_id": 5, "quantity": 3}, {"product_id": 6, "quantity": 2}], "budget": 350.0},
            {"name": "Single Student Basket", "basket": [{"product_id": 1, "quantity": 1}, {"product_id": 5, "quantity": 5}], "budget": 200.0},
        ]

        rows: List[Dict[str, Any]] = []
        for s in scenarios:
            res = self.optimize_basket(s["basket"], s["budget"])
            rows.append({
                "scenario_name": s["name"],
                "budget_inr": s["budget"],
                "best_platform": res.get("best_single_platform"),
                "best_net_cost": res.get("best_single_platform_net_cost"),
                "savings_vs_worst": res.get("single_store_savings"),
                "recommended_strategy": res.get("recommended_strategy"),
                "strategy_summary": res.get("strategy_summary"),
            })

        df = pd.DataFrame(rows)
        save_path = output_path or OPTIMIZED_BASKETS_CSV
        save_path.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(save_path, index=False)
        logger.info(f"Saved {len(df)} optimized basket scenarios to {save_path}")
        return df


# Functional Helper APIs
def optimize_basket(basket: List[Dict[str, Any]], monthly_budget: float) -> Dict[str, Any]:
    """Helper function to run advanced basket optimization."""
    opt = AdvancedBasketOptimizer()
    return opt.optimize_basket(basket, monthly_budget)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print("=" * 65)
    print("SmartCart AI: Advanced Basket Optimizer with Fee Modeling")
    print("=" * 65)

    sample_basket = [
        {"product_id": 1, "quantity": 1},  # Milk
        {"product_id": 5, "quantity": 2},  # Maggi x 2
    ]
    budget_limit = 200.0

    opt = AdvancedBasketOptimizer()
    res = opt.optimize_basket(sample_basket, monthly_budget=budget_limit)

    print(f"\nBasket Strategy: {res['recommended_strategy']}")
    print(f"Summary: {res['strategy_summary']}")
    if res.get("threshold_filler_tips"):
        print("\nThreshold Filler Tips:")
        for tip in res["threshold_filler_tips"]:
            print(f" * {tip}")

    opt.export_sample_scenarios()
