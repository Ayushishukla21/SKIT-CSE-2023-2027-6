"""Tests for Collector Feed Export, Genuine Non-Demo Ingestion, Future-Horizon ML & Backend Contract Check.

Role: Ayushi Shukla (23ESKCS039) - AI Lead, Data Engineering & Integration
"""

from pathlib import Path
import tempfile
import unittest
import pandas as pd

from data_pipeline.genuine_ml_pipeline import (
    build_strict_future_dataset,
    evaluate_future_horizon_models,
)
from data_pipeline.integration_contract_check import run_integration_contract_check
from data_pipeline.manual_or_live_ingest import GenuinePriceIngestor
from data_pipeline.scraper.collector_feed_exporter import FEEDS_DIR, PLATFORM_FILENAMES, export_collector_feeds


class TestIntegrationAndGenuineML(unittest.TestCase):

    def test_collector_feeds_export_and_match_backend_contracts(self):
        """Per-platform feeds must be generated and pass Chahak's collector normalization & catalog matching."""
        export_collector_feeds()
        for _, fname in PLATFORM_FILENAMES.items():
            self.assertTrue((FEEDS_DIR / fname).exists())

        report = run_integration_contract_check()
        self.assertEqual(report["overall_status"], "PASS")
        self.assertTrue(report["prediction_service_compatible"])
        self.assertEqual(report["backend_files_modified"], 0)
        self.assertEqual(report["frontend_files_modified"], 0)
        for fname, stats in report["collector_feeds"].items():
            self.assertEqual(stats["status"], "PASS", f"Feed {fname} failed: {stats}")
            self.assertEqual(stats["matched"], 6)

    def test_genuine_price_ingestor_validation_and_rejection(self):
        """GenuinePriceIngestor must accept valid non-demo rows and reject mismatches."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            csv_in = tmp / "real_input.csv"
            pd.DataFrame([
                {
                    "product_id": 1,
                    "platform_id": 1,
                    "name": "Amul Taaza Milk",
                    "brand": "Amul",
                    "quantity": 1,
                    "unit": "L",
                    "price": 68.0,
                    "available": True,
                    "currency": "INR",
                    "observed_at": "2026-12-30T10:00:00Z",
                    "source": "manual",
                    "pincode": "302017",
                },
                {
                    # Invalid brand -> must be rejected cleanly
                    "product_id": 5,
                    "platform_id": 2,
                    "name": "Maggi 2-Minute Noodles",
                    "brand": "WrongBrand",
                    "quantity": 70,
                    "unit": "g",
                    "price": 14.0,
                    "available": True,
                    "currency": "INR",
                    "observed_at": "2026-12-30T10:00:00Z",
                    "source": "manual",
                    "pincode": "302017",
                },
            ]).to_csv(csv_in, index=False)

            ingestor = GenuinePriceIngestor(genuine_history_path=tmp / "genuine_hist.csv")
            res = ingestor.ingest_csv(csv_in, default_source="manual", export_feeds=False)
            self.assertEqual(res["accepted"], 1)
            self.assertEqual(res["rejected"], 1)
            self.assertEqual(res["total_genuine_history_rows"], 1)

    def test_strict_future_horizon_pipeline_and_genuine_guard(self):
        """Verify strict target_recorded_at > recorded_at pairs and genuine-only threshold check."""
        # Genuine-only must honestly report INSUFFICIENT_GENUINE_DATA on demo-only frame
        demo_only = pd.DataFrame([
            {
                "product_id": 1,
                "platform_id": 1,
                "price": 68.0,
                "available": True,
                "recorded_at": "2026-09-01T10:00:00Z",
                "source": "demo",
            }
        ])
        genuine_res = evaluate_future_horizon_models(df=demo_only, genuine_only=True)
        self.assertEqual(genuine_res["status"], "INSUFFICIENT_GENUINE_DATA")

        # On merged historical series, pairs must strictly have target_recorded_at > recorded_at
        full_bench = evaluate_future_horizon_models(genuine_only=False)
        self.assertEqual(full_bench["status"], "OK")
        self.assertGreater(full_bench["supervised_pairs"], 100)
        self.assertIn("naive_persistence_baseline", full_bench)
        self.assertIn("best_future_model", full_bench)

        # Verify no same-timestamp leakage in built dataset
        sup_df = build_strict_future_dataset(
            pd.read_csv(Path(__file__).resolve().parent.parent / "data" / "processed" / "historical_prices_clean.csv")
        )
        self.assertTrue((sup_df["target_recorded_at"] > sup_df["recorded_at"]).all())


if __name__ == "__main__":
    unittest.main()
