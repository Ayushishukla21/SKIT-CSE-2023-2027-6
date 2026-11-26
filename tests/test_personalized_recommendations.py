"""Unit tests for Personalized and Healthier Grocery Recommendations (Sprint 5).

Role: Ayushi Shukla (23ESKCS039) - AI Lead, ML Prediction, Smart Recommendations & Budget Planning
"""

import unittest
from pathlib import Path
import pandas as pd

from data_pipeline.personalized_recommendations import (
    PersonalizedRecommendationEngine,
    get_personalized_alternatives,
    generate_alternatives_report,
    EXTENDED_CATALOG,
)

BASE_DIR = Path(__file__).resolve().parent.parent


class TestPersonalizedRecommendations(unittest.TestCase):

    def setUp(self):
        self.engine = PersonalizedRecommendationEngine()

    def test_catalog_metadata_and_alternatives_exist(self):
        """Verify all 6 canonical products have health tags, scores, and alternative items."""
        self.assertEqual(len(EXTENDED_CATALOG), 6)
        for p_id, meta in EXTENDED_CATALOG.items():
            self.assertIn("health_score", meta)
            self.assertIn("health_tag", meta)
            self.assertIn("alternatives", meta)
            self.assertGreaterEqual(len(meta["alternatives"]), 1)

    def test_input_validation(self):
        """Invalid inputs must raise ValueError."""
        with self.assertRaises(ValueError):
            self.engine.get_alternatives_for_product(product_id=99, base_price=50.0)

        with self.assertRaises(ValueError):
            self.engine.get_alternatives_for_product(product_id=1, base_price=-10.0)

        with self.assertRaises(ValueError):
            self.engine.get_alternatives_for_product(product_id=1, base_price=50.0, profile="UNKNOWN")

    def test_profile_filtering(self):
        """Profiles must correctly filter recommendation types."""
        # Budget conscious profile
        budget_alts = self.engine.get_alternatives_for_product(
            product_id=2, base_price=265.0, profile="BUDGET_CONSCIOUS"
        )
        self.assertGreater(len(budget_alts), 0)
        for a in budget_alts:
            self.assertEqual(a["recommendation_type"], "BUDGET_ALTERNATIVE")

        # Health first profile
        health_alts = self.engine.get_alternatives_for_product(
            product_id=2, base_price=265.0, profile="HEALTH_FIRST"
        )
        self.assertGreater(len(health_alts), 0)
        for a in health_alts:
            self.assertEqual(a["recommendation_type"], "HEALTHIER_SWAP")

        # Balanced profile returns both
        balanced_alts = self.engine.get_alternatives_for_product(
            product_id=2, base_price=265.0, profile="BALANCED"
        )
        self.assertEqual(len(balanced_alts), 2)

    def test_generate_alternatives_catalog_and_export(self):
        """Verify export to CSV."""
        df = self.engine.generate_alternatives_catalog()
        self.assertIsInstance(df, pd.DataFrame)
        self.assertGreaterEqual(len(df), 12)

        expected_cols = [
            "product_id",
            "product_name",
            "category",
            "alternative_product",
            "recommendation_type",
            "health_benefit",
            "estimated_price",
        ]
        for col in expected_cols:
            self.assertIn(col, df.columns)

    def test_functional_helpers(self):
        """Verify functional helper APIs work seamlessly."""
        alts = get_personalized_alternatives(1, 68.0, "BALANCED")
        self.assertIsInstance(alts, list)
        self.assertEqual(len(alts), 2)

        df = generate_alternatives_report()
        self.assertGreaterEqual(len(df), 12)


if __name__ == "__main__":
    unittest.main()
