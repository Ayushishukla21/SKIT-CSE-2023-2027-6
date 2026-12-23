"""Tests for Unified Live Data Loader, Configurable LiveScraperRunner & ModelRetrainer.

Role: Ayushi Shukla (23ESKCS039) - AI Lead, Data Engineering, Scraping & MLOps Automation
"""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock
import pandas as pd

from data_pipeline.alert_engine import SmartAlertEngine
from data_pipeline.budget_planner import SmartBudgetPlanner
from data_pipeline.data_loader import load_latest_snapshot, load_merged_history
from data_pipeline.fake_discount_detector import FakeDiscountDetector
from data_pipeline.model_retrainer import ModelRetrainer, VERSIONS_PATH
from data_pipeline.recommendation_engine import SmartRecommendationEngine
from data_pipeline.scraper.compliance import RateLimiter
from data_pipeline.scraper.fetcher import PoliteHttpFetcher
from data_pipeline.scraper.live_runner import LiveScraperRunner


class TestUnifiedLoaderAndLiveRunner(unittest.TestCase):

    def test_load_latest_snapshot_prefers_scraped_with_mrp(self):
        """load_latest_snapshot should return scraped_prices_latest with MRP column intact."""
        df, src = load_latest_snapshot(prefer_scraped=True)
        self.assertFalse(df.empty)
        self.assertTrue(src.startswith("scraped:"))
        self.assertIn("mrp", df.columns)

    def test_load_merged_history_combines_historical_and_scraped(self):
        """load_merged_history must preserve provenance and deduplicate cleanly."""
        merged = load_merged_history(include_scraped_history=True)
        self.assertGreaterEqual(len(merged), 960)
        self.assertIn("source", merged.columns)
        dups = merged.duplicated(subset=["product_id", "platform_id", "recorded_at"]).sum()
        self.assertEqual(dups, 0)

    def test_decision_engines_read_latest_scraped_snapshot(self):
        """All Sprint 5 engines must cleanly initialize using the unified scraped snapshot."""
        rec = SmartRecommendationEngine()
        disc = FakeDiscountDetector()
        bud = SmartBudgetPlanner()
        alt = SmartAlertEngine()

        self.assertTrue(rec.snapshot_source.startswith("scraped:"))
        self.assertTrue(disc.snapshot_source.startswith("scraped:"))
        self.assertTrue(bud.snapshot_source.startswith("scraped:"))
        self.assertTrue(alt.snapshot_source.startswith("scraped:"))

        # Verify FakeDiscountDetector uses actual scraped MRP (e.g. Aashirvaad Atta Zepto MRP 285 vs 259)
        audit_df = disc.audit_all_current_prices()
        atta_zepto = audit_df[
            (audit_df["product_id"] == 2) & (audit_df["platform"] == "Zepto")
        ].iloc[0]
        self.assertEqual(atta_zepto["reference_mrp"], 285.0)

    def test_live_runner_handles_authorized_json_feed_mode(self):
        """LiveScraperRunner must parse mocked authorized JSON feed endpoints cleanly."""
        feed_payload = json.dumps({
            "items": [
                {
                    "name": "Amul Taaza Milk",
                    "brand": "Amul",
                    "pack_size": "1 L",
                    "in_stock": True,
                    "pricing": {"selling_price": 66.0, "mrp": 72.0, "currency": "INR"},
                }
            ]
        })
        session = MagicMock()
        robots_resp = MagicMock(status_code=200, text="User-agent: *\nAllow: /\n")
        feed_resp = MagicMock(status_code=200, text=feed_payload)

        def mock_get(url, timeout=10.0):
            return robots_resp if url.endswith("/robots.txt") else feed_resp

        session.get.side_effect = mock_get
        fetcher = PoliteHttpFetcher(session=session, rate_limiter=RateLimiter(min_delay_seconds=0.0))

        with tempfile.TemporaryDirectory() as tmpdir:
            cfg_path = Path(tmpdir) / "targets.json"
            cfg_path.write_text(
                json.dumps({
                    "compliance_policy": {"respect_robots_txt": True},
                    "platforms": {
                        "2": {
                            "name": "Zepto",
                            "authorized_feed_url": "https://api.authorized-partner.local/zepto/feed.json",
                            "enabled": True,
                        }
                    },
                }),
                encoding="utf-8",
            )
            runner = LiveScraperRunner(config_path=cfg_path, fetcher=fetcher)
            res = runner.run(mode="auto", export_files=False)
            self.assertEqual(res["summary"]["clean_matched_records"], 1)
            self.assertEqual(res["clean_df"].iloc[0]["source"], "authorized")
            self.assertEqual(res["clean_df"].iloc[0]["price"], 66.0)


class TestModelRetrainer(unittest.TestCase):

    def test_drift_detection_and_retrain_versioning(self):
        """ModelRetrainer must detect price drift and record model_versions.json on retrain."""
        retrainer = ModelRetrainer(drift_pct_threshold=5.0, min_new_rows_for_retrain=1)

        base_df = pd.DataFrame([
            {"product_id": 1, "platform_id": 1, "price": 68.0, "available": True},
        ])
        drifted_df = pd.DataFrame([
            {"product_id": 1, "platform_id": 1, "price": 80.0, "available": True},
        ])
        drift = retrainer.check_data_drift(baseline_df=base_df, scraped_hist_df=drifted_df)
        self.assertTrue(drift["drift_detected"])
        self.assertGreater(drift["max_mean_shift_pct"], 10.0)

        res = retrainer.retrain_and_version(force=True, save_artifacts=True)
        self.assertEqual(res["status"], "RETRAINED")
        self.assertTrue(res["promoted"])
        self.assertGreaterEqual(res["dataset_rows"], 917)
        self.assertTrue(VERSIONS_PATH.exists())


if __name__ == "__main__":
    unittest.main()
