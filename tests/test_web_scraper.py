"""Comprehensive Unit & Integration Tests for SmartCart AI Web Scraping Package.

Role: Ayushi Shukla (23ESKCS039) - Data Engineering & Web Scraping Module
"""

import json
from pathlib import Path
import unittest
from unittest.mock import MagicMock
import pandas as pd

from data_pipeline.scraper import (
    BlinkitParser,
    BotProtectionDetector,
    FlipkartMinutesParser,
    InstamartParser,
    PoliteHttpFetcher,
    RateLimiter,
    RobotsComplianceChecker,
    ScraperService,
    ZeptoParser,
    run_scraper,
)
from data_pipeline.scraper.scraper_service import (
    CLEAN_SCRAPED_CSV,
    RAW_SCRAPED_CSV,
    REJECTED_SCRAPED_CSV,
    SCRAPER_LOG_JSON,
)


class TestWebScraperCompliance(unittest.TestCase):

    def test_robots_compliance_allows_and_disallows_paths(self):
        """RobotsComplianceChecker must enforce Allow/Disallow directives cleanly."""
        checker = RobotsComplianceChecker(user_agent="SmartCartAIBot/1.0")
        robots_txt = (
            "User-agent: *\n"
            "Disallow: /checkout\n"
            "Disallow: /cart\n"
            "Allow: /products/\n"
        )
        checker.load_rules_from_text("https://example-store.local", robots_txt)

        self.assertTrue(checker.is_allowed("https://example-store.local/products/milk"))
        self.assertFalse(checker.is_allowed("https://example-store.local/checkout"))
        self.assertFalse(checker.is_allowed("https://example-store.local/cart/items"))
        self.assertFalse(checker.is_allowed("ftp://invalid-scheme.local/file"))

    def test_rate_limiter_enforces_domain_delay(self):
        """RateLimiter must sleep for remaining window between back-to-back calls."""
        current_time = [100.0]
        slept = []

        def fake_clock():
            return current_time[0]

        def fake_sleep(seconds):
            slept.append(seconds)
            current_time[0] += seconds

        limiter = RateLimiter(min_delay_seconds=2.0, clock=fake_clock, sleeper=fake_sleep)
        w1 = limiter.wait_if_needed("https://store.example.com/a")
        self.assertEqual(w1, 0.0)

        current_time[0] += 0.5  # Only 0.5s elapsed -> should wait ~1.5s
        w2 = limiter.wait_if_needed("https://store.example.com/b")
        self.assertAlmostEqual(w2, 1.5, places=2)
        self.assertEqual(len(slept), 1)

    def test_bot_protection_detector_never_bypasses_captcha_or_waf(self):
        """BotProtectionDetector must flag 403/429 and CAPTCHA pages immediately."""
        self.assertIsNotNone(BotProtectionDetector.check_response(403, "Forbidden"))
        self.assertIsNotNone(BotProtectionDetector.check_response(429, "Too Many Requests"))
        self.assertIsNotNone(
            BotProtectionDetector.check_response(
                200, "<html><div class='cf-turnstile'>Verify you are human</div></html>"
            )
        )
        self.assertIsNone(
            BotProtectionDetector.check_response(
                200, "<html><div class='product-title'>Tata Salt 1 kg ₹28</div></html>"
            )
        )

    def test_polite_fetcher_aborts_on_robots_or_captcha_with_mocked_session(self):
        """PoliteHttpFetcher must block disallowed paths and CAPTCHA responses cleanly."""
        session = MagicMock()
        robots_resp = MagicMock(status_code=200, text="User-agent: *\nDisallow: /private\n")
        captcha_resp = MagicMock(status_code=200, text="<html>Please solve g-recaptcha to continue</html>")
        ok_resp = MagicMock(status_code=200, text="<html><div>Amul Milk ₹68</div></html>")

        def mock_get(url, timeout=10.0):
            if url.endswith("/robots.txt"):
                return robots_resp
            if "/captcha" in url:
                return captcha_resp
            return ok_resp

        session.get.side_effect = mock_get
        limiter = RateLimiter(min_delay_seconds=0.0)
        fetcher = PoliteHttpFetcher(session=session, rate_limiter=limiter)

        disallowed = fetcher.fetch_url("https://demo.local/private/feed")
        self.assertEqual(disallowed.status, "DISALLOWED_BY_ROBOTS")

        blocked = fetcher.fetch_url("https://demo.local/products/captcha")
        self.assertEqual(blocked.status, "BLOCKED_BY_BOT_PROTECTION")

        allowed = fetcher.fetch_url("https://demo.local/products/milk")
        self.assertEqual(allowed.status, "OK")
        self.assertIn("Amul Milk", allowed.html)


class TestWebScraperParsersAndService(unittest.TestCase):

    def test_platform_parsers_extract_cards_and_jsonld(self):
        """Verify BeautifulSoup parsers handle DOM cards, OOS items, and Schema.org JSON-LD."""
        html_jsonld = """
        <html><head>
        <script type="application/ld+json">
        {"@type": "Product", "name": "Amul Taaza Milk 1 L", "brand": {"name": "Amul"},
         "offers": {"price": "68.00", "priceCurrency": "INR", "availability": "https://schema.org/InStock"}}
        </script>
        </head><body></body></html>
        """
        parser = BlinkitParser()
        cards = parser.parse_html(html_jsonld)
        self.assertEqual(len(cards), 1)
        self.assertEqual(cards[0].raw_title, "Amul Taaza Milk 1 L")
        self.assertEqual(cards[0].selling_price, 68.0)
        self.assertTrue(cards[0].available)

        # Out-of-stock DOM parsing must set selling_price=None
        zepto_html = """
        <div class="zepto-product-card" data-available="false">
          <h3 class="product-title">Tata Tea 250g</h3>
          <span class="selling-price">₹0.00</span>
          <span class="stock-status">Out of Stock</span>
        </div>
        """
        z_cards = ZeptoParser().parse_html(zepto_html)
        self.assertEqual(len(z_cards), 1)
        self.assertFalse(z_cards[0].available)
        self.assertIsNone(z_cards[0].selling_price)

    def test_scraper_service_snapshot_pipeline_end_to_end(self):
        """Verify ScraperService parses all 4 platform snapshots and writes contract-valid CSVs."""
        result = run_scraper(mode="snapshot")
        summary = result["summary"]
        clean_df = result["clean_df"]
        rejected_df = result["rejected_df"]

        self.assertEqual(summary["mode"], "snapshot")
        self.assertEqual(summary["total_cards_parsed"], 25)
        self.assertEqual(summary["clean_matched_records"], 24)
        self.assertEqual(summary["rejected_records"], 1)  # 500 ml unmatched pack rejected

        # Verify output files created
        self.assertTrue(RAW_SCRAPED_CSV.exists())
        self.assertTrue(CLEAN_SCRAPED_CSV.exists())
        self.assertTrue(REJECTED_SCRAPED_CSV.exists())
        self.assertTrue(SCRAPER_LOG_JSON.exists())

        # Verify 6 products x 4 platforms = 24 canonical records
        self.assertEqual(clean_df["product_id"].nunique(), 6)
        self.assertEqual(clean_df["platform_id"].nunique(), 4)

        # Verify unavailable Tata Tea (product 4) on Flipkart Minutes (platform 4) has NaN price (never 0)
        tea_fm = clean_df[(clean_df["product_id"] == 4) & (clean_df["platform_id"] == 4)].iloc[0]
        self.assertFalse(bool(tea_fm["available"]))
        self.assertTrue(pd.isna(tea_fm["price"]))

        # Verify rejected 500 ml variant recorded cleanly with reason
        self.assertEqual(len(rejected_df), 1)
        self.assertEqual(rejected_df.iloc[0]["rejection_reason"], "NO_CANONICAL_CATALOG_MATCH")

        # Verify run log JSON schema
        with open(SCRAPER_LOG_JSON, "r", encoding="utf-8") as f:
            log_data = json.load(f)
        self.assertEqual(log_data["clean_matched_records"], 24)
        self.assertEqual(set(log_data["platforms"].keys()), {"Blinkit", "Zepto", "Instamart", "Flipkart Minutes"})


if __name__ == "__main__":
    unittest.main()
