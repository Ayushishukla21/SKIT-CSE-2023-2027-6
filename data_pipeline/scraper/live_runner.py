"""Configurable Live & Feed Scraper Runner for SmartCart AI.

Role: Ayushi Shukla (23ESKCS039) - Data Engineering & Automated Price Collection

Supports running configured storefront targets from `data/scraper_targets.json` across:
- `auto`: uses authorized live/feed endpoints when configured, else snapshot HTML targets
- `snapshot`: deterministic local HTML snapshot parsing across all 4 platforms
- `live`: polite HTTP scraping respecting robots.txt and rate limits (halting on CAPTCHA/WAF)
- `feed`: structured JSON partner/API payload parsing via JsonFeedAdapter
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import logging
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional
import pandas as pd

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from data_pipeline.scraper.adapters import JsonFeedAdapter
from data_pipeline.scraper.collector_feed_exporter import export_collector_feeds
from data_pipeline.scraper.fetcher import PoliteHttpFetcher
from data_pipeline.scraper.health_monitor import ScraperHealthMonitor
from data_pipeline.scraper.ingestion import ScrapeIngestionBridge
from data_pipeline.scraper.parsers import get_parser_for_platform
from data_pipeline.scraper.scraper_service import (
    CLEAN_SCRAPED_CSV,
    RAW_SCRAPED_CSV,
    REJECTED_SCRAPED_CSV,
    SCRAPER_LOG_JSON,
    ScraperService,
)

TARGETS_CONFIG_PATH = BASE_DIR / "data" / "scraper_targets.json"


class LiveScraperRunner:
    """Executes configured platform targets across HTML, JSON feed, or snapshot modes."""

    def __init__(
        self,
        config_path: Optional[Path] = None,
        fetcher: Optional[PoliteHttpFetcher] = None,
    ) -> None:
        self.config_path = config_path or TARGETS_CONFIG_PATH
        self.config = self._load_config(self.config_path)
        self.fetcher = fetcher or PoliteHttpFetcher()
        self.service = ScraperService(fetcher=self.fetcher)

    @staticmethod
    def _load_config(path: Path) -> Dict[str, Any]:
        if not path.exists():
            raise FileNotFoundError(f"Scraper targets config not found: {path}")
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)

    def _fetch_json_feed(self, url: str, respect_robots: bool = True) -> Optional[Dict[str, Any]]:
        fetch_res = self.fetcher.fetch_url(url, respect_robots=respect_robots, allow_when_robots_unreachable=True)
        if fetch_res.status != "OK":
            logger.warning(f"JSON feed fetch unsuccessful ({fetch_res.status}): {fetch_res.error}")
            return None
        try:
            return json.loads(fetch_res.html)
        except json.JSONDecodeError as exc:
            logger.warning(f"Invalid JSON payload from {url}: {exc}")
            return None

    def run(self, mode: str = "auto", export_files: bool = True) -> Dict[str, Any]:
        """Run all enabled targets from config, ingest updates, and run health audit."""
        if mode not in ("auto", "snapshot", "live", "feed"):
            raise ValueError(f"Unsupported mode '{mode}'. Use auto, snapshot, live, or feed.")

        policy = self.config.get("compliance_policy", {})
        respect_robots = bool(policy.get("respect_robots_txt", True))
        platforms_cfg = self.config.get("platforms", {})

        recorded_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
        all_raw: List[Dict[str, Any]] = []
        all_clean: List[Dict[str, Any]] = []
        all_rejected: List[Dict[str, Any]] = []
        telemetry: Dict[str, Dict[str, Any]] = {}

        for pid_str, pcfg in sorted(platforms_cfg.items(), key=lambda kv: int(kv[0])):
            plat_id = int(pid_str)
            plat_name = str(pcfg.get("name", f"Platform {plat_id}"))
            if not pcfg.get("enabled", True):
                telemetry[plat_name] = {"platform_id": plat_id, "fetch_status": "DISABLED"}
                continue

            feed_url = pcfg.get("authorized_feed_url")
            live_url = pcfg.get("live_url")
            snap_rel = pcfg.get("snapshot_path")

            chosen_mode = mode
            if mode == "auto":
                if feed_url:
                    chosen_mode = "feed"
                elif live_url:
                    chosen_mode = "live"
                else:
                    chosen_mode = "snapshot"

            cards = []
            source_url = ""
            source_type = "snapshot_html"

            if chosen_mode == "feed":
                if not feed_url:
                    telemetry[plat_name] = {"platform_id": plat_id, "fetch_status": "SKIPPED_NO_FEED_URL"}
                    continue
                payload = self._fetch_json_feed(str(feed_url), respect_robots=respect_robots)
                if payload is None:
                    telemetry[plat_name] = {"platform_id": plat_id, "fetch_status": "FEED_ERROR"}
                    continue
                adapter = JsonFeedAdapter(platform_id=plat_id, platform_name=plat_name)
                cards = adapter.parse_feed(payload)
                source_url = str(feed_url)
                source_type = "authorized"
            elif chosen_mode == "live":
                if not live_url:
                    telemetry[plat_name] = {"platform_id": plat_id, "fetch_status": "SKIPPED_NO_LIVE_URL"}
                    continue
                fetch_res = self.fetcher.fetch_url(str(live_url), respect_robots=respect_robots)
                if fetch_res.status != "OK":
                    telemetry[plat_name] = {
                        "platform_id": plat_id,
                        "fetch_status": fetch_res.status,
                        "error": fetch_res.error,
                    }
                    continue
                cards = get_parser_for_platform(plat_id).parse_html(fetch_res.html)
                source_url = fetch_res.source_url
                source_type = "authorized"
            else:
                if not snap_rel:
                    telemetry[plat_name] = {"platform_id": plat_id, "fetch_status": "SKIPPED_NO_SNAPSHOT"}
                    continue
                snap_path = Path(snap_rel)
                if not snap_path.is_absolute():
                    snap_path = BASE_DIR / snap_path
                fetch_res = self.fetcher.fetch_snapshot(snap_path)
                if fetch_res.status != "OK":
                    telemetry[plat_name] = {
                        "platform_id": plat_id,
                        "fetch_status": fetch_res.status,
                        "error": fetch_res.error,
                    }
                    continue
                cards = get_parser_for_platform(plat_id).parse_html(fetch_res.html)
                source_url = fetch_res.source_url
                source_type = "snapshot_html"

            raw_rows, clean_rows, rej_rows = self.service._normalize_and_match_cards(
                cards=cards,
                source_url=source_url,
                source_type=source_type,
                recorded_at=recorded_at,
            )
            all_raw.extend(raw_rows)
            all_clean.extend(clean_rows)
            all_rejected.extend(rej_rows)

            telemetry[plat_name] = {
                "platform_id": plat_id,
                "mode_used": chosen_mode,
                "fetch_status": "OK",
                "cards_parsed": len(cards),
                "matched_clean": len(clean_rows),
                "rejected": len(rej_rows),
            }

        raw_df = pd.DataFrame(all_raw)
        clean_df = pd.DataFrame(all_clean)
        if not clean_df.empty:
            clean_df = clean_df.sort_values(["product_id", "platform_id"]).reset_index(drop=True)
        rejected_df = pd.DataFrame(all_rejected)

        summary = {
            "executed_at": recorded_at,
            "requested_mode": mode,
            "total_cards_parsed": len(all_raw),
            "clean_matched_records": len(all_clean),
            "rejected_records": len(all_rejected),
            "match_rate_pct": round((len(all_clean) / len(all_raw)) * 100, 1) if all_raw else 0.0,
            "platforms": telemetry,
        }

        if export_files:
            RAW_SCRAPED_CSV.parent.mkdir(parents=True, exist_ok=True)
            CLEAN_SCRAPED_CSV.parent.mkdir(parents=True, exist_ok=True)
            raw_df.to_csv(RAW_SCRAPED_CSV, index=False)
            clean_df.to_csv(CLEAN_SCRAPED_CSV, index=False)
            rejected_df.to_csv(REJECTED_SCRAPED_CSV, index=False)
            with open(SCRAPER_LOG_JSON, "w", encoding="utf-8") as f:
                json.dump(summary, f, indent=2)
            if not clean_df.empty:
                export_collector_feeds(source_df=clean_df, pincode="302017")

        ingestion_res = (
            ScrapeIngestionBridge().ingest(scraped_df=clean_df, export_files=export_files)
            if not clean_df.empty
            else {"counts": {"inserted": 0, "updated": 0, "unchanged": 0, "stale": 0}, "total_history_rows": 0}
        )
        health_report = (
            ScraperHealthMonitor().evaluate(scraped_df=clean_df)
            if not clean_df.empty
            else {"status": "WARNING", "coverage_pct": 0.0, "anomalies_count": 0}
        )

        return {
            "summary": summary,
            "ingestion": ingestion_res,
            "health": health_report,
            "clean_df": clean_df,
        }


def main() -> None:
    parser = argparse.ArgumentParser(description="SmartCart AI Configurable Storefront Scraper Runner")
    parser.add_argument("--mode", choices=["auto", "snapshot", "live", "feed"], default="auto")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO)
    res = LiveScraperRunner().run(mode=args.mode, export_files=True)
    print(json.dumps({"summary": res["summary"], "health": res["health"]}, indent=2))


if __name__ == "__main__":
    main()
