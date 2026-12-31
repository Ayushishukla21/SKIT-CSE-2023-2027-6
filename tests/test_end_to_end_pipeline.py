"""End-to-end integration tests for the master AI/Data pipeline & buying advice.

Role: Ayushi Shukla (23ESKCS039) - AI Lead, ML Prediction, Smart Recommendations, Chatbot & Budget Planning
"""

import json
import unittest
from pathlib import Path

from data_pipeline.price_prediction_model import (
    SmartCartPricePredictor,
    MODEL_PATH,
    EVALUATION_REPORT_CSV,
)
from data_pipeline.run_pipeline import run_full_pipeline, INSIGHTS_SUMMARY_JSON


class TestEndToEndPipeline(unittest.TestCase):

    def test_predict_with_buying_advice(self):
        """Verify Buy-Now vs Wait advisory output from SmartCartPricePredictor."""
        predictor = SmartCartPricePredictor.load(MODEL_PATH)
        history = [
            {"recorded_at": "2026-09-01T10:00:00Z", "price": 65.0},
            {"recorded_at": "2026-09-05T10:00:00Z", "price": 68.0},
        ]
        advice = predictor.predict_with_buying_advice(
            product_id=1, platform_id=1, history=history, days=7
        )
        self.assertIn(advice["decision"], ["BUY_NOW", "WAIT", "BUY_AS_NEEDED"])
        self.assertEqual(len(advice["predictions"]), 7)
        self.assertIn("best_date_to_buy", advice)
        self.assertIn("reason", advice)

    def test_run_full_pipeline_executes_all_steps(self):
        """Verify all pipeline steps (including web scraper) complete cleanly and export unified JSON summary."""
        summary = run_full_pipeline(export_summary=True)
        self.assertEqual(summary["step_0_web_scraping"]["clean_matched_records"], 24)
        self.assertEqual(summary["step_0_web_scraping"]["health_status"], "HEALTHY")
        self.assertEqual(summary["step_0_web_scraping"]["coverage_pct"], 100.0)
        self.assertEqual(summary["step_1_data_prep"], "COMPLETED")
        self.assertEqual(summary["step_2_coverage"]["total_records"], 960)
        self.assertGreaterEqual(summary["step_5_ml_model"]["dataset_rows"], 917)
        self.assertIsNotNone(summary["step_5_ml_model"]["overall_mean_mape_pct"])
        self.assertGreaterEqual(summary["step_5_ml_model"]["time_series_cv"]["folds"], 2)
        self.assertTrue(summary["dataset_validation_passed"])
        self.assertEqual(summary["integration_contract_status"], "PASS")
        self.assertEqual(summary["future_horizon_benchmark"]["status"], "OK")
        self.assertTrue(EVALUATION_REPORT_CSV.exists())
        self.assertGreaterEqual(summary["step_7_offers"]["active_offers_analyzed"], 2)
        self.assertEqual(summary["step_8_recommendations"]["products_recommended"], 6)
        self.assertGreaterEqual(summary["step_12_chatbot"]["sample_queries_verified"], 6)
        self.assertTrue(INSIGHTS_SUMMARY_JSON.exists())

        with open(INSIGHTS_SUMMARY_JSON, "r", encoding="utf-8") as f:
            exported = json.load(f)
        self.assertGreaterEqual(exported["step_5_ml_model"]["dataset_rows"], 917)


if __name__ == "__main__":
    unittest.main()
