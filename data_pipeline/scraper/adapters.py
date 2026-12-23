"""Multi-Source Storefront Adapters (JSON Partner Feeds & Optional Dynamic Renderer) for SmartCart AI.

Role: Ayushi Shukla (23ESKCS039) - Data Engineering & Web Scraping Module
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from data_pipeline.scraper.compliance import BotProtectionDetector
from data_pipeline.scraper.parsers import ScrapedCard, parse_price_value

logger = logging.getLogger(__name__)


class JsonFeedAdapter:
    """Parses structured JSON payloads from authorized grocery APIs or partner feeds."""

    def __init__(self, platform_id: int, platform_name: str) -> None:
        if platform_id not in (1, 2, 3, 4):
            raise ValueError(f"Unsupported platform_id: {platform_id}")
        self.platform_id = platform_id
        self.platform_name = platform_name

    def parse_feed(self, payload: Dict[str, Any]) -> List[ScrapedCard]:
        """Extract ScrapedCard records from normalized or nested storefront JSON."""
        items = payload.get("items") or payload.get("products") or []
        if not isinstance(items, list):
            return []

        cards: List[ScrapedCard] = []
        for item in items:
            if not isinstance(item, dict):
                continue

            raw_title = str(item.get("name") or item.get("title") or "").strip()
            if not raw_title:
                continue

            raw_brand = item.get("brand")
            pack = item.get("pack_size") or item.get("unit")
            full_title = (
                f"{raw_title} {pack}".strip()
                if pack and str(pack).lower() not in raw_title.lower()
                else raw_title
            )

            available = bool(item.get("in_stock", item.get("available", True)))
            pricing = item.get("pricing") if isinstance(item.get("pricing"), dict) else item

            selling_raw = pricing.get("selling_price", pricing.get("price"))
            mrp_raw = pricing.get("mrp")
            offer_text = item.get("offer_title") or pricing.get("offer_badge")

            selling_price = parse_price_value(str(selling_raw)) if (available and selling_raw is not None) else None
            mrp_val = parse_price_value(str(mrp_raw)) if mrp_raw is not None else None
            disc_amt = (
                round(mrp_val - selling_price, 2)
                if available and selling_price is not None and mrp_val is not None and mrp_val >= selling_price
                else 0.0
            )

            cards.append(
                ScrapedCard(
                    platform_id=self.platform_id,
                    platform=self.platform_name,
                    raw_title=full_title,
                    raw_brand=str(raw_brand) if raw_brand else None,
                    pack_size_text=str(pack) if pack else None,
                    price_text=str(selling_raw) if selling_raw is not None else None,
                    mrp_text=str(mrp_raw) if mrp_raw is not None else None,
                    offer_text=str(offer_text) if offer_text else None,
                    stock_text="In Stock" if available else "Out of Stock",
                    selling_price=selling_price,
                    mrp=mrp_val,
                    discount_amount=disc_amt,
                    available=available,
                    currency=str(pricing.get("currency") or "INR"),
                )
            )

        return cards


class DynamicPlaywrightAdapter:
    """Optional Playwright rendered-DOM capture hook (halting immediately on anti-bot gates)."""

    @staticmethod
    def is_available() -> bool:
        try:
            __import__("playwright")
            return True
        except ImportError:
            return False

    def capture_html(self, url: str, timeout_ms: int = 15000) -> Dict[str, Any]:
        """Capture rendered HTML if Playwright is installed; never bypasses CAPTCHAs or WAF blocks."""
        if not self.is_available():
            return {
                "status": "DEPENDENCY_NOT_INSTALLED",
                "url": url,
                "html": "",
                "error": "Playwright package is not installed in this environment.",
            }

        from playwright.sync_api import sync_playwright

        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                page = browser.new_page()
                resp = page.goto(url, timeout=timeout_ms, wait_until="domcontentloaded")
                status_code = resp.status if resp else 200
                html = page.content()
                browser.close()
        except Exception as exc:
            return {"status": "RENDER_ERROR", "url": url, "html": "", "error": str(exc)}

        block_reason = BotProtectionDetector.check_response(status_code, html)
        if block_reason:
            return {
                "status": "BLOCKED_BY_BOT_PROTECTION",
                "url": url,
                "html": "",
                "error": block_reason,
            }

        return {"status": "OK", "url": url, "http_status": status_code, "html": html}
