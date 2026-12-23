"""ScraperService Orchestrator for SmartCart AI (SRS Figure 5.5 & Section 6.2).

Role: Ayushi Shukla (23ESKCS039) - Data Engineering & Web Scraping Module

Collects platform storefront listings via HTML snapshots or authorized HTTP targets,
parses cards with BeautifulSoup, resolves canonical product IDs using CanonicalMatcher,
enforces DATA_SCHEMA.md & price_monitor_service.py validation contracts, and exports:
- data/raw/scraped_listings_raw.csv
- data/processed/scraped_prices_latest.csv
- data/processed/scraped_rejected_listings.csv
- data/processed/scraper_run_log.json
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
from pathlib import Path
import sys
import time
from typing import Any, Dict, List, Optional, Tuple
import pandas as pd

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from data_pipeline.canonical_matcher import match_product
from data_pipeline.scraper.fetcher import FetchResult, PoliteHttpFetcher
from data_pipeline.scraper.parsers import ScrapedCard, get_parser_for_platform

DATA_DIR = BASE_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
SNAPSHOTS_DIR = RAW_DIR / "html_snapshots"

RAW_SCRAPED_CSV = RAW_DIR / "scraped_listings_raw.csv"
CLEAN_SCRAPED_CSV = PROCESSED_DIR / "scraped_prices_latest.csv"
REJECTED_SCRAPED_CSV = PROCESSED_DIR / "scraped_rejected_listings.csv"
SCRAPER_LOG_JSON = PROCESSED_DIR / "scraper_run_log.json"

DEFAULT_SNAPSHOT_TARGETS: Dict[int, Path] = {
    1: SNAPSHOTS_DIR / "blinkit.html",
    2: SNAPSHOTS_DIR / "zepto.html",
    3: SNAPSHOTS_DIR / "instamart.html",
    4: SNAPSHOTS_DIR / "flipkart_minutes.html",
}

PLATFORM_NAMES: Dict[int, str] = {
    1: "Blinkit",
    2: "Zepto",
    3: "Instamart",
    4: "Flipkart Minutes",
}


class ScraperService:
    """Orchestrates compliant scraping, parsing, canonical matching, and clean CSV export."""

    def __init__(
        self,
        fetcher: Optional[PoliteHttpFetcher] = None,
        snapshot_targets: Optional[Dict[int, Path]] = None,
    ) -> None:
        self.fetcher = fetcher or PoliteHttpFetcher()
        self.snapshot_targets = snapshot_targets or DEFAULT_SNAPSHOT_TARGETS

    def _normalize_and_match_cards(
        self,
        cards: List[ScrapedCard],
        source_url: str,
        source_type: str,
        recorded_at: str,
    ) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]]]:
        """Convert parsed cards into raw records, clean canonical records, and rejected rows."""
        raw_rows: List[Dict[str, Any]] = []
        clean_rows: List[Dict[str, Any]] = []
        rejected_rows: List[Dict[str, Any]] = []

        seen_keys = set()

        for card in cards:
            raw_rows.append({
                "platform_id": card.platform_id,
                "platform": card.platform,
                "raw_title": card.raw_title,
                "raw_brand": card.raw_brand,
                "pack_size_text": card.pack_size_text,
                "price_text": card.price_text,
                "mrp_text": card.mrp_text,
                "offer_text": card.offer_text,
                "stock_text": card.stock_text,
                "source_url": source_url,
                "scraped_at": recorded_at,
            })

            matched = match_product(card.raw_title)
            if not matched:
                rejected_rows.append({
                    "platform_id": card.platform_id,
                    "platform": card.platform,
                    "raw_title": card.raw_title,
                    "price_text": card.price_text,
                    "available": card.available,
                    "rejection_reason": "NO_CANONICAL_CATALOG_MATCH",
                })
                continue

            if card.available:
                if card.selling_price is None or card.selling_price <= 0:
                    rejected_rows.append({
                        "platform_id": card.platform_id,
                        "platform": card.platform,
                        "raw_title": card.raw_title,
                        "price_text": card.price_text,
                        "available": card.available,
                        "rejection_reason": "INVALID_OR_MISSING_PRICE_WHILE_AVAILABLE",
                    })
                    continue
                clean_price: Optional[float] = round(float(card.selling_price), 2)
            else:
                # Contract rule: unavailable items strictly have null price, never 0
                clean_price = None

            dedup_key = (matched["canonical_product_id"], card.platform_id)
            if dedup_key in seen_keys:
                rejected_rows.append({
                    "platform_id": card.platform_id,
                    "platform": card.platform,
                    "raw_title": card.raw_title,
                    "price_text": card.price_text,
                    "available": card.available,
                    "rejection_reason": "DUPLICATE_PRODUCT_PLATFORM_IN_RUN",
                })
                continue
            seen_keys.add(dedup_key)

            clean_rows.append({
                "product_id": matched["canonical_product_id"],
                "product_name": matched["canonical_name"],
                "brand": matched["brand"],
                "category": matched["category"],
                "platform_id": card.platform_id,
                "platform": card.platform,
                "price": clean_price,
                "mrp": round(float(card.mrp), 2) if card.mrp is not None and card.mrp > 0 else None,
                "discount_amount": card.discount_amount,
                "currency": card.currency,
                "available": card.available,
                "recorded_at": recorded_at,
                "quantity": matched["quantity"],
                "unit": matched["unit"],
                "source": source_type,
                "match_confidence": matched["confidence_score"],
                "name": matched["canonical_name"],  # Compatible with price_monitor_service listing check
                "observed_at": recorded_at,
            })

        return raw_rows, clean_rows, rejected_rows

    def run(
        self,
        mode: str = "snapshot",
        live_urls: Optional[Dict[int, str]] = None,
        respect_robots: bool = True,
        export_files: bool = True,
    ) -> Dict[str, Any]:
        """Execute scraping across platforms in 'snapshot' or 'live' mode."""
        if mode not in ("snapshot", "live"):
            raise ValueError(f"Invalid scraper mode '{mode}'. Use 'snapshot' or 'live'.")

        start_ts = time.time()
        recorded_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
        source_type = "snapshot_html" if mode == "snapshot" else "authorized"

        all_raw: List[Dict[str, Any]] = []
        all_clean: List[Dict[str, Any]] = []
        all_rejected: List[Dict[str, Any]] = []
        platform_telemetry: Dict[str, Dict[str, Any]] = {}

        targets = self.snapshot_targets if mode == "snapshot" else (live_urls or {})

        for plat_id in sorted(PLATFORM_NAMES.keys()):
            plat_name = PLATFORM_NAMES[plat_id]
            target = targets.get(plat_id)

            if target is None:
                platform_telemetry[plat_name] = {
                    "platform_id": plat_id,
                    "fetch_status": "SKIPPED_NO_TARGET",
                    "cards_parsed": 0,
                    "matched_clean": 0,
                    "rejected": 0,
                }
                continue

            fetch_res: FetchResult = (
                self.fetcher.fetch_snapshot(Path(target))
                if mode == "snapshot"
                else self.fetcher.fetch_url(str(target), respect_robots=respect_robots)
            )

            if fetch_res.status != "OK":
                platform_telemetry[plat_name] = {
                    "platform_id": plat_id,
                    "fetch_status": fetch_res.status,
                    "http_status": fetch_res.http_status,
                    "error": fetch_res.error,
                    "cards_parsed": 0,
                    "matched_clean": 0,
                    "rejected": 0,
                }
                continue

            parser = get_parser_for_platform(plat_id)
            cards = parser.parse_html(fetch_res.html)
            raw_rows, clean_rows, rejected_rows = self._normalize_and_match_cards(
                cards=cards,
                source_url=fetch_res.source_url,
                source_type=source_type,
                recorded_at=recorded_at,
            )

            all_raw.extend(raw_rows)
            all_clean.extend(clean_rows)
            all_rejected.extend(rejected_rows)

            platform_telemetry[plat_name] = {
                "platform_id": plat_id,
                "fetch_status": "OK",
                "source_url": fetch_res.source_url,
                "cards_parsed": len(cards),
                "matched_clean": len(clean_rows),
                "rejected": len(rejected_rows),
            }

        raw_df = pd.DataFrame(all_raw)
        clean_df = pd.DataFrame(all_clean)
        if not clean_df.empty:
            clean_df = clean_df.sort_values(["product_id", "platform_id"]).reset_index(drop=True)
        rejected_df = pd.DataFrame(all_rejected)

        elapsed = round(time.time() - start_ts, 3)
        summary = {
            "executed_at": recorded_at,
            "mode": mode,
            "data_source_label": "OFFLINE HTML SNAPSHOT DEMO" if mode == "snapshot" else "LIVE AUTHORIZED WEB SCRAPE",
            "total_cards_parsed": len(all_raw),
            "clean_matched_records": len(all_clean),
            "rejected_records": len(all_rejected),
            "match_rate_pct": round((len(all_clean) / len(all_raw)) * 100, 1) if all_raw else 0.0,
            "elapsed_seconds": elapsed,
            "platforms": platform_telemetry,
        }

        if export_files:
            RAW_DIR.mkdir(parents=True, exist_ok=True)
            PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
            raw_df.to_csv(RAW_SCRAPED_CSV, index=False)
            clean_df.to_csv(CLEAN_SCRAPED_CSV, index=False)
            rejected_df.to_csv(REJECTED_SCRAPED_CSV, index=False)
            with open(SCRAPER_LOG_JSON, "w", encoding="utf-8") as f:
                json.dump(summary, f, indent=2)
            logger.info(
                f"Scraper exported {len(clean_df)} clean records, {len(rejected_df)} rejected records."
            )

        return {
            "summary": summary,
            "raw_df": raw_df,
            "clean_df": clean_df,
            "rejected_df": rejected_df,
        }


def run_scraper(mode: str = "snapshot", live_urls: Optional[Dict[int, str]] = None) -> Dict[str, Any]:
    """Convenience entrypoint for running SmartCart AI web scraper."""
    service = ScraperService()
    return service.run(mode=mode, live_urls=live_urls)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print("=" * 65)
    print("SmartCart AI: Web Scraping & Extraction Pipeline (Ayushi Shukla)")
    print("=" * 65)
    res = run_scraper(mode="snapshot")
    s = res["summary"]
    print(f"Mode:             {s['mode']} ({s['data_source_label']})")
    print(f"Cards Parsed:     {s['total_cards_parsed']}")
    print(f"Matched Clean:    {s['clean_matched_records']} ({s['match_rate_pct']}%)")
    print(f"Rejected Cards:   {s['rejected_records']}")
    for pname, tel in s["platforms"].items():
        print(f" * {pname:16s}: status={tel['fetch_status']}, parsed={tel['cards_parsed']}, clean={tel['matched_clean']}, rejected={tel['rejected']}")
