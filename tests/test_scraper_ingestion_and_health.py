"""Unit & Integration Tests for Scrape Ingestion Bridge, Health Monitor & Multi-Source Adapters.

Role: Ayushi Shukla (23ESKCS039) - Data Engineering & Web Scraping Module
"""

from pathlib import Path
import tempfile
import unittest
import pandas as pd

from data_pipeline.scraper import (
    DynamicPlaywrightAdapter,
    JsonFeedAdapter,
    ScrapeIngestionBridge,
    ScraperHealthMonitor,
    run_scheduled_scrape_refresh,
)
from data_pipeline.scraper.health_monitor import HEALTH_REPORT_JSON
from data_pipeline.scraper.ingestion import PENDING_UPDATES_CSV, SCRAPED_HISTORY_CSV


class TestScraperIngestionAndHealth(unittest.TestCase):

    def test_json_feed_adapter_parses_items_and_oos(self):
        """JsonFeedAdapter must parse authorized partner JSON payloads into ScrapedCard objects."""
        payload = {
            "items": [
                {
                    "name": "Amul Taaza Milk",
                    "brand": "Amul",
                    "pack_size": "1 L",
                    "in_stock": True,
                    "pricing": {"selling_price": 66.0, "mrp": 70.0, "currency": "INR"},
                    "offer_title": "Save INR 4",
                },
                {
                    "name": "Tata Tea",
                    "brand": "Tata",
                    "pack_size": "250 g",
                    "in_stock": False,
                    "pricing": {"selling_price": 0.0, "mrp": 155.0},
                },
            ]
        }
        adapter = JsonFeedAdapter(platform_id=2, platform_name="Zepto")
        cards = adapter.parse_feed(payload)

        self.assertEqual(len(cards), 2)
        self.assertEqual(cards[0].selling_price, 66.0)
        self.assertEqual(cards[0].discount_amount, 4.0)
        self.assertTrue(cards[0].available)

        self.assertFalse(cards[1].available)
        self.assertIsNone(cards[1].selling_price)

    def test_playwright_adapter_handles_missing_dependency_safely(self):
        """DynamicPlaywrightAdapter must fail gracefully if Playwright is not installed."""
        adapter = DynamicPlaywrightAdapter()
        if not adapter.is_available():
            res = adapter.capture_html("https://example.local")
            self.assertEqual(res["status"], "DEPENDENCY_NOT_INSTALLED")

    def test_scrape_ingestion_bridge_idempotency_and_stale_rejection(self):
        """ScrapeIngestionBridge must handle insert, unchanged, update, and stale timestamps cleanly."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            bridge = ScrapeIngestionBridge(
                history_path=tmp / "history.csv",
                pending_updates_path=tmp / "pending.csv",
            )

            base_batch = pd.DataFrame([
                {
                    "product_id": 1,
                    "product_name": "Amul Taaza Milk",
                    "brand": "Amul",
                    "category": "Dairy",
                    "platform_id": 1,
                    "platform": "Blinkit",
                    "price": 68.0,
                    "currency": "INR",
                    "available": True,
                    "recorded_at": "2026-12-23T10:00:00Z",
                    "quantity": 1.0,
                    "unit": "L",
                    "source": "snapshot_html",
                }
            ])

            # 1. Initial insert
            r1 = bridge.ingest(base_batch, export_files=True)
            self.assertEqual(r1["counts"]["inserted"], 1)
            self.assertEqual(r1["total_history_rows"], 1)

            # 2. Repeat unchanged price with newer timestamp -> unchanged (no duplicate row)
            same_batch = base_batch.copy()
            same_batch["recorded_at"] = "2026-12-23T11:00:00Z"
            r2 = bridge.ingest(same_batch, export_files=True)
            self.assertEqual(r2["counts"]["unchanged"], 1)
            self.assertEqual(r2["total_history_rows"], 1)

            # 3. Older timestamp -> stale (ignored)
            stale_batch = base_batch.copy()
            stale_batch["recorded_at"] = "2026-12-22T08:00:00Z"
            stale_batch["price"] = 60.0
            r3 = bridge.ingest(stale_batch, export_files=True)
            self.assertEqual(r3["counts"]["stale"], 1)
            self.assertEqual(r3["total_history_rows"], 1)

            # 4. Changed price with newer timestamp -> updated (new row appended)
            changed_batch = base_batch.copy()
            changed_batch["recorded_at"] = "2026-12-23T12:00:00Z"
            changed_batch["price"] = 69.5
            r4 = bridge.ingest(changed_batch, export_files=True)
            self.assertEqual(r4["counts"]["updated"], 1)
            self.assertEqual(r4["total_history_rows"], 2)
            self.assertEqual(r4["pending_updates_count"], 1)

    def test_health_monitor_flags_anomalies_and_low_coverage(self):
        """ScraperHealthMonitor must detect price drift anomalies and low selector coverage."""
        baseline_df = pd.DataFrame([
            {"product_id": 1, "platform_id": 1, "price": 68.0, "available": True},
        ])
        anomalous_df = pd.DataFrame([
            {
                "product_id": 1,
                "product_name": "Amul Taaza Milk",
                "platform_id": 1,
                "platform": "Blinkit",
                "price": 120.0,  # >20% spike vs 68.0
                "available": True,
            }
        ])
        with tempfile.TemporaryDirectory() as tmpdir:
            report = ScraperHealthMonitor(anomaly_pct_threshold=20.0, min_coverage_pct=80.0).evaluate(
                scraped_df=anomalous_df,
                baseline_df=baseline_df,
                export_path=Path(tmpdir) / "health.json",
            )
            self.assertEqual(report["status"], "WARNING")
            self.assertEqual(report["anomalies_count"], 1)
            self.assertEqual(len(report["warnings"]), 2)

    def test_scheduled_scrape_refresh_end_to_end(self):
        """Verify scheduled refresh writes scraped_price_history, pending_backend_updates, and health report."""
        out = run_scheduled_scrape_refresh(mode="snapshot")
        self.assertEqual(out["scrape_summary"]["clean_matched_records"], 24)
        self.assertEqual(out["health_report"]["status"], "HEALTHY")
        self.assertEqual(out["health_report"]["coverage_pct"], 100.0)
        self.assertTrue(SCRAPED_HISTORY_CSV.exists())
        self.assertTrue(PENDING_UPDATES_CSV.exists())
        self.assertTrue(HEALTH_REPORT_JSON.exists())


if __name__ == "__main__":
    unittest.main()
