"""Unit tests for Advanced Basket Optimizer with Delivery Fee & Threshold Analysis (Sprint 5).

Role: Ayushi Shukla (23ESKCS039) - AI Lead, ML Prediction, Smart Recommendations & Budget Planning
"""

import unittest
from pathlib import Path
import pandas as pd

from data_pipeline.basket_optimizer import (
    AdvancedBasketOptimizer,
    optimize_basket,
    PLATFORM_FEE_RULES,
)

BASE_DIR = Path(__file__).resolve().parent.parent


class TestBasketOptimizer(unittest.TestCase):

    def setUp(self):
        self.optimizer = AdvancedBasketOptimizer()
        self.sample_basket = [
            {"product_id": 1, "quantity": 1},  # Milk (~68)
            {"product_id": 5, "quantity": 2},  # Maggi x 2 (~28)
        ]

    def test_validation_empty_basket_and_invalid_budget(self):
        """Empty basket or non-positive budget must raise ValueError."""
        with self.assertRaises(ValueError):
            self.optimizer.optimize_basket([], monthly_budget=200.0)

        with self.assertRaises(ValueError):
            self.optimizer.optimize_basket(self.sample_basket, monthly_budget=0.0)

        with self.assertRaises(ValueError):
            self.optimizer.optimize_basket(self.sample_basket, monthly_budget=-50.0)

    def test_platform_fee_rules_structure(self):
        """Verify delivery fee rules exist for all 4 quick-commerce platforms."""
        self.assertEqual(len(PLATFORM_FEE_RULES), 4)
        for plat_id, rules in PLATFORM_FEE_RULES.items():
            self.assertIn("name", rules)
            self.assertIn("base_delivery_fee", rules)
            self.assertIn("free_delivery_threshold", rules)
            self.assertGreater(rules["free_delivery_threshold"], 100.0)

    def test_delivery_fee_applied_below_threshold(self):
        """Subtotal below threshold must incur base delivery fee."""
        # Single milk carton (~68 INR) is below 199 threshold
        small_basket = [{"product_id": 1, "quantity": 1}]
        res = self.optimizer.calculate_platform_net_cost(small_basket, platform_id=2)  # Zepto
        self.assertEqual(res["platform_name"], "Zepto")
        self.assertGreater(res["delivery_fee"], 0.0)
        self.assertEqual(res["delivery_fee"], PLATFORM_FEE_RULES[2]["base_delivery_fee"])
        self.assertAlmostEqual(res["net_total_cost"], res["subtotal"] + res["delivery_fee"], places=2)

    def test_free_delivery_applied_above_threshold(self):
        """Subtotal above free delivery threshold must waive delivery fee (0 INR)."""
        # Atta x 2 (~520 INR) easily exceeds 199 and 249 thresholds
        large_basket = [{"product_id": 2, "quantity": 2}]
        res = self.optimizer.calculate_platform_net_cost(large_basket, platform_id=1)  # Blinkit
        self.assertEqual(res["delivery_fee"], 0.0)
        self.assertEqual(res["threshold_gap"], 0.0)
        self.assertEqual(res["net_total_cost"], res["subtotal"])

    def test_optimize_basket_returns_best_single_platform(self):
        """Optimizer must rank complete platforms and identify the best single platform."""
        res = self.optimizer.optimize_basket(self.sample_basket, monthly_budget=300.0)
        self.assertEqual(res["status"], "SUCCESS")
        self.assertIn("best_single_platform", res)
        self.assertIn("best_single_platform_net_cost", res)
        self.assertIn("worst_single_platform_net_cost", res)
        self.assertLessEqual(res["best_single_platform_net_cost"], res["worst_single_platform_net_cost"])
        self.assertIn(res["recommended_strategy"], ["SINGLE_STORE_ORDER", "SPLIT_STORE_ORDER"])

    def test_export_sample_scenarios(self):
        """Verify scenario export to CSV."""
        df = self.optimizer.export_sample_scenarios()
        self.assertIsInstance(df, pd.DataFrame)
        self.assertGreaterEqual(len(df), 3)
        self.assertIn("scenario_name", df.columns)
        self.assertIn("best_platform", df.columns)
        self.assertIn("recommended_strategy", df.columns)

    def test_functional_helper(self):
        """Verify optimize_basket helper function works."""
        res = optimize_basket(self.sample_basket, 250.0)
        self.assertEqual(res["status"], "SUCCESS")
        self.assertIn("best_single_platform", res)


if __name__ == "__main__":
    unittest.main()
