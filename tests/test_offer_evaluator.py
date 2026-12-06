"""Unit tests for Offer & Coupon Impact Evaluator.

Role: Ayushi Shukla (23ESKCS039) - AI Lead, ML Prediction, Smart Recommendations & Budget Planning
"""

import unittest
from pathlib import Path
import pandas as pd

from data_pipeline.offer_evaluator import (
    OfferEvaluator,
    analyze_offers,
    PLATFORM_COUPONS,
)

BASE_DIR = Path(__file__).resolve().parent.parent


class TestOfferEvaluator(unittest.TestCase):

    def setUp(self):
        self.evaluator = OfferEvaluator()

    def test_get_active_offers_loads_catalog_offers(self):
        """Verify active offers follow API_CONTRACT.md 2.2 (final_selling_price is not double-discounted)."""
        offers = self.evaluator.get_active_offers()
        self.assertGreaterEqual(len(offers), 2)
        for o in offers:
            self.assertIn("product_name", o)
            self.assertIn("platform", o)
            self.assertIn("discount_amount", o)
            self.assertGreater(o["discount_amount"], 0.0)
            if o["final_selling_price"] is not None:
                self.assertAlmostEqual(
                    o["pre_offer_price"],
                    o["final_selling_price"] + o["discount_amount"],
                    places=2,
                )

    def test_get_active_offers_filtered_by_product(self):
        """Filtering by product_id returns only offers for that product; invalid ID raises ValueError."""
        atta_offers = self.evaluator.get_active_offers(product_id=2)
        self.assertGreaterEqual(len(atta_offers), 1)
        for o in atta_offers:
            self.assertEqual(o["product_id"], 2)

        with self.assertRaises(ValueError):
            self.evaluator.get_active_offers(product_id=999)

    def test_coupon_evaluation_eligible_and_ineligible(self):
        """Cart coupon eligibility and discount math must be exact."""
        # Blinkit threshold is 399, discount 20
        eligible = self.evaluator.evaluate_coupon_for_cart(platform_id=1, cart_subtotal=450.0)
        self.assertTrue(eligible["eligible"])
        self.assertEqual(eligible["applied_discount_inr"], 20.0)
        self.assertEqual(eligible["net_after_coupon_inr"], 430.0)
        self.assertEqual(eligible["gap_to_unlock_inr"], 0.0)

        ineligible = self.evaluator.evaluate_coupon_for_cart(platform_id=1, cart_subtotal=350.0)
        self.assertFalse(ineligible["eligible"])
        self.assertEqual(ineligible["applied_discount_inr"], 0.0)
        self.assertEqual(ineligible["gap_to_unlock_inr"], 49.0)
        self.assertEqual(ineligible["net_after_coupon_inr"], 350.0)

    def test_coupon_validation_invalid_inputs(self):
        """Invalid platform ID or negative subtotal must raise ValueError."""
        with self.assertRaises(ValueError):
            self.evaluator.evaluate_coupon_for_cart(platform_id=99, cart_subtotal=400.0)

        with self.assertRaises(ValueError):
            self.evaluator.evaluate_coupon_for_cart(platform_id=1, cart_subtotal=-10.0)

    def test_analyze_product_offers_csv_export(self):
        """Verify offer analysis dataframe and CSV export."""
        df = analyze_offers()
        self.assertIsInstance(df, pd.DataFrame)
        self.assertGreaterEqual(len(df), 2)
        self.assertIn("is_cheapest_or_tied", df.columns)
        self.assertIn("offer_enabled_win", df.columns)
        export_path = BASE_DIR / "data" / "processed" / "offer_analysis.csv"
        self.assertTrue(export_path.exists())


if __name__ == "__main__":
    unittest.main()
