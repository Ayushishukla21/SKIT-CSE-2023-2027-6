"""Scheduled Scrape Refresh, History Accumulation & Health Check Runner for SmartCart AI.

Role: Ayushi Shukla (23ESKCS039) - Data Engineering & Web Scraping Module
"""

from __future__ import annotations

import logging
from pathlib import Path
import sys
from typing import Any, Dict, Optional

BASE_DIR = Path(__file__).resolve().parent.parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from data_pipeline.scraper.health_monitor import ScraperHealthMonitor
from data_pipeline.scraper.ingestion import ScrapeIngestionBridge
from data_pipeline.scraper.scraper_service import ScraperService

logger = logging.getLogger(__name__)


def run_scheduled_scrape_refresh(
    mode: str = "snapshot",
    live_urls: Optional[Dict[int, str]] = None,
) -> Dict[str, Any]:
    """Execute scrape -> idempotent history ingestion -> selector/anomaly health audit."""
    service = ScraperService()
    scrape_result = service.run(mode=mode, live_urls=live_urls, export_files=True)

    bridge = ScrapeIngestionBridge()
    ingestion_result = bridge.ingest(scraped_df=scrape_result["clean_df"], export_files=True)

    monitor = ScraperHealthMonitor()
    health_report = monitor.evaluate(scraped_df=scrape_result["clean_df"])

    return {
        "scrape_summary": scrape_result["summary"],
        "ingestion_counts": ingestion_result["counts"],
        "total_scraped_history_rows": ingestion_result["total_history_rows"],
        "pending_backend_updates": ingestion_result["pending_updates_count"],
        "health_report": health_report,
    }


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print("=" * 65)
    print("SmartCart AI: Scheduled Scrape Refresh & Health Audit")
    print("=" * 65)
    out = run_scheduled_scrape_refresh(mode="snapshot")
    print(f"Scrape Clean Records:   {out['scrape_summary']['clean_matched_records']}")
    print(f"Ingestion Delta Counts: {out['ingestion_counts']}")
    print(f"Total History Rows:     {out['total_scraped_history_rows']}")
    print(f"Health Status:          {out['health_report']['status']} ({out['health_report']['coverage_pct']}% coverage)")
