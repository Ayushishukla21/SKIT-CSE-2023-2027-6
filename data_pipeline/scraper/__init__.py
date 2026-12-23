"""SmartCart AI Ethical Web Scraping Package (SRS Section 1.3, 3.3 & Figure 5.5).

Role: Ayushi Shukla (23ESKCS039) - Data Engineering & Automated Price Collection Pipeline
"""

from data_pipeline.scraper.adapters import DynamicPlaywrightAdapter, JsonFeedAdapter
from data_pipeline.scraper.compliance import (
    BotProtectionDetectedError,
    BotProtectionDetector,
    RateLimiter,
    RobotsComplianceChecker,
)
from data_pipeline.scraper.fetcher import FetchResult, PoliteHttpFetcher
from data_pipeline.scraper.health_monitor import ScraperHealthMonitor
from data_pipeline.scraper.ingestion import ScrapeIngestionBridge
from data_pipeline.scraper.live_runner import LiveScraperRunner
from data_pipeline.scraper.parsers import (
    BlinkitParser,
    FlipkartMinutesParser,
    InstamartParser,
    ScrapedCard,
    ZeptoParser,
    get_parser_for_platform,
)
from data_pipeline.scraper.scheduled_refresh import run_scheduled_scrape_refresh
from data_pipeline.scraper.scraper_service import ScraperService, run_scraper

__all__ = [
    "BlinkitParser",
    "BotProtectionDetectedError",
    "BotProtectionDetector",
    "DynamicPlaywrightAdapter",
    "FetchResult",
    "FlipkartMinutesParser",
    "InstamartParser",
    "JsonFeedAdapter",
    "LiveScraperRunner",
    "PoliteHttpFetcher",
    "RateLimiter",
    "RobotsComplianceChecker",
    "ScrapeIngestionBridge",
    "ScrapedCard",
    "ScraperHealthMonitor",
    "ScraperService",
    "ZeptoParser",
    "get_parser_for_platform",
    "run_scheduled_scrape_refresh",
    "run_scraper",
]
