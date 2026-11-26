"""Unit tests for Fake Discount & Price Hike Detection Module (Sprint 4/5).

Role: Ayushi Shukla (23ESKCS039) - AI Lead, ML Prediction, Smart Recommendations & Budget Planning
"""

import unittest
from pathlib import Path
import pandas as pd

from data_pipeline.fake_discount_detector import (
    FakeDiscountDetector,
    verify_discount,
    audit_discounts,
    PRODUCT_CATALOG,
    PLATFORM_CATALOG,
)

BASE_DIR = Path(__file__).resolve().parent.parent


class TestFakeDiscountDetector(unittest.TestCase):

    def setUp(self):
        self.detector = FakeDiscountDetector()

    def test_input_validation_invalid_ids(self):
        """Invalid product ID or platform ID must raise ValueError."""
        with self.assertRaises(ValueError):
            self.detector.verify_discount(product_id=99, platform_id=1, offered_price=50.0)

        with self.assertRaises(ValueError):
            self.detector.verify_discount(product_id=1, platform_id=99, offered_price=50.0)

        with self.assertRaises(ValueError):
            self.detector.verify_discount(product_id=1, platform_id=1, offered_price=-10.0)

    def test_genuine_deal_detection(self):
        """Price significantly below historical mean must be classified as GENUINE_DEAL."""
        # Amul Milk (ID 1) typical mean is ~68 INR. Offered price 60 INR is a genuine deal.
        res = self.detector.verify_discount(product_id=1, platform_id=1, offered_price=60.0)
        self.assertEqual(res["discount_status"], "GENUINE_DEAL")
        self.assertFalse(res["is_fake_discount"])
        self.assertLessEqual(res["fake_discount_risk_score"], 20.0)
        self.assertGreater(res["real_saving_vs_mean_inr"], 0.0)

    def test_fake_discount_detection(self):
        """Claimed discount against MRP where selling price >= historical mean must be flagged as FAKE_DISCOUNT."""
        # Amul Milk (ID 1) mean is ~68 INR. Claimed MRP 85, offered 69.
        res = self.detector.verify_discount(
            product_id=1, platform_id=1, offered_price=69.0, claimed_mrp=85.0
        )
        self.assertEqual(res["discount_status"], "FAKE_DISCOUNT")
        self.assertTrue(res["is_fake_discount"])
        self.assertGreaterEqual(res["fake_discount_risk_score"], 70.0)
        self.assertIn("Deceptive Discount Detected", res["verdict"])

    def test_price_hike_disguised_as_sale_detection(self):
        """Offered price >5% above historical mean must be flagged as PRICE_HIKE_DISGUISED_AS_SALE."""
        # Amul Milk typical price ~68 INR. Price 75 INR (+10%) is an artificial hike.
        res = self.detector.verify_discount(
            product_id=1, platform_id=1, offered_price=75.0, claimed_mrp=90.0
        )
        self.assertEqual(res["discount_status"], "PRICE_HIKE_DISGUISED_AS_SALE")
        self.assertTrue(res["is_fake_discount"])
        self.assertGreaterEqual(res["fake_discount_risk_score"], 90.0)

    def test_audit_all_current_prices_and_export(self):
        """Verify bulk audit runs and exports CSV."""
        df = self.detector.audit_all_current_prices()
        self.assertIsInstance(df, pd.DataFrame)
        self.assertGreater(len(df), 15)

        expected_cols = [
            "product_id",
            "product_name",
            "platform",
            "offered_price",
            "reference_mrp",
            "discount_status",
            "risk_score",
            "is_fake",
            "verdict",
        ]
        for col in expected_cols:
            self.assertIn(col, df.columns)

    def test_functional_helpers(self):
        """Verify functional helper APIs work seamlessly."""
        single_res = verify_discount(product_id=2, platform_id=2, offered_price=250.0)
        self.assertIn("discount_status", single_res)

        bulk_df = audit_discounts()
        self.assertGreater(len(bulk_df), 0)


if __name__ == "__main__":
    unittest.main()
