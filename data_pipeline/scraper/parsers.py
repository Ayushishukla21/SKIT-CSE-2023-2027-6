"""BeautifulSoup HTML & Schema.org JSON-LD Storefront Parsers for SmartCart AI.

Extracts structured grocery product listings across the 4 supported platforms:
1 = Blinkit
2 = Zepto
3 = Instamart
4 = Flipkart Minutes
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
import json
import logging
import re
from typing import Any, Dict, List, Optional
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

OUT_OF_STOCK_PHRASES = (
    "out of stock",
    "currently unavailable",
    "sold out",
    "notify me",
    "unavailable",
)


@dataclass
class ScrapedCard:
    """Raw extracted grocery listing from a platform storefront HTML page."""

    platform_id: int
    platform: str
    raw_title: str
    raw_brand: Optional[str]
    pack_size_text: Optional[str]
    price_text: Optional[str]
    mrp_text: Optional[str]
    offer_text: Optional[str]
    stock_text: str
    selling_price: Optional[float]
    mrp: Optional[float]
    discount_amount: float
    available: bool
    currency: str = "INR"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def parse_price_value(price_text: Optional[str]) -> Optional[float]:
    """Parse Indian currency price strings like '₹68', 'Rs. 1,299.50', 'INR 27' into float."""
    if price_text is None:
        return None
    text = str(price_text).strip()
    if not text:
        return None
    lower = text.lower()
    if any(phrase in lower for phrase in OUT_OF_STOCK_PHRASES):
        return None
    cleaned = re.sub(r"(?:₹|rs\.?|inr)", "", text, flags=re.IGNORECASE)
    cleaned = cleaned.replace(",", "").strip()
    match = re.search(r"(-?\d+(?:\.\d+)?)", cleaned)
    if not match:
        return None
    value = round(float(match.group(1)), 2)
    return value


def infer_availability(stock_text: Optional[str], attr_value: Optional[str] = None) -> bool:
    """Infer boolean availability from badge/button text and DOM attributes."""
    if attr_value is not None:
        val = str(attr_value).strip().lower()
        if val in ("false", "0", "no", "out_of_stock", "unavailable"):
            return False
        if val in ("true", "1", "yes", "in_stock", "available"):
            return True
    combined = (stock_text or "").strip().lower()
    if any(phrase in combined for phrase in OUT_OF_STOCK_PHRASES):
        return False
    return True


def _extract_jsonld_products(soup: BeautifulSoup) -> List[Dict[str, Any]]:
    """Extract Schema.org Product entries embedded inside <script type='application/ld+json'>."""
    products: List[Dict[str, Any]] = []
    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        raw = script.string or script.get_text()
        if not raw or not raw.strip():
            continue
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            continue
        items = data if isinstance(data, list) else [data]
        for entry in items:
            if isinstance(entry, dict) and entry.get("@type") == "Product":
                products.append(entry)
    return products


class BasePlatformParser:
    """Base BeautifulSoup DOM + JSON-LD parser for quick-commerce product cards."""

    platform_id: int = 0
    platform_name: str = ""
    card_selector: str = "[data-testid='product-card']"
    title_selector: str = ".product-title"
    brand_selector: str = ".product-brand"
    pack_selector: str = ".product-weight"
    price_selector: str = ".selling-price"
    mrp_selector: str = ".mrp-price"
    offer_selector: str = ".offer-badge"
    stock_selector: str = ".stock-status"

    def _text(self, node: Any, selector: str) -> str:
        el = node.select_one(selector)
        return el.get_text(" ", strip=True) if el else ""

    def parse_html(self, html_text: str) -> List[ScrapedCard]:
        """Parse storefront HTML using platform selectors, falling back to JSON-LD."""
        if not html_text or not html_text.strip():
            return []

        soup = BeautifulSoup(html_text, "html.parser")
        cards: List[ScrapedCard] = []

        for node in soup.select(self.card_selector):
            raw_title = self._text(node, self.title_selector)
            if not raw_title:
                continue
            raw_brand = self._text(node, self.brand_selector) or None
            pack_text = self._text(node, self.pack_selector) or None
            full_title = f"{raw_title} {pack_text}".strip() if pack_text and pack_text.lower() not in raw_title.lower() else raw_title

            price_text = self._text(node, self.price_selector) or None
            mrp_text = self._text(node, self.mrp_selector) or None
            offer_text = self._text(node, self.offer_selector) or None
            stock_text = self._text(node, self.stock_selector)

            attr_avail = node.get("data-available")
            available = infer_availability(stock_text, str(attr_avail) if attr_avail is not None else None)

            selling_price = parse_price_value(price_text) if available else None
            if available and (selling_price is None or selling_price <= 0):
                # Reject non-positive/missing price unless explicitly kept for pipeline rejection handling
                selling_price = parse_price_value(price_text)

            mrp_val = parse_price_value(mrp_text)
            if available and selling_price is not None and mrp_val is not None and mrp_val >= selling_price:
                disc_amt = round(mrp_val - selling_price, 2)
            else:
                disc_amt = 0.0

            cards.append(
                ScrapedCard(
                    platform_id=self.platform_id,
                    platform=self.platform_name,
                    raw_title=full_title,
                    raw_brand=raw_brand,
                    pack_size_text=pack_text,
                    price_text=price_text,
                    mrp_text=mrp_text,
                    offer_text=offer_text,
                    stock_text=stock_text or ("In Stock" if available else "Out of Stock"),
                    selling_price=selling_price,
                    mrp=mrp_val,
                    discount_amount=disc_amt,
                    available=available,
                )
            )

        if cards:
            return cards

        # Fallback: Schema.org JSON-LD extraction
        for prod in _extract_jsonld_products(soup):
            name = str(prod.get("name") or "").strip()
            if not name:
                continue
            offers = prod.get("offers") or {}
            if isinstance(offers, list) and offers:
                offers = offers[0]
            avail_url = str(offers.get("availability", ""))
            available = "OutOfStock" not in avail_url
            price_val = parse_price_value(str(offers.get("price"))) if available and offers.get("price") is not None else None
            brand_obj = prod.get("brand")
            brand_name = brand_obj.get("name") if isinstance(brand_obj, dict) else brand_obj
            cards.append(
                ScrapedCard(
                    platform_id=self.platform_id,
                    platform=self.platform_name,
                    raw_title=name,
                    raw_brand=str(brand_name) if brand_name else None,
                    pack_size_text=None,
                    price_text=str(offers.get("price")) if offers.get("price") is not None else None,
                    mrp_text=None,
                    offer_text=None,
                    stock_text="In Stock" if available else "Out of Stock",
                    selling_price=price_val,
                    mrp=None,
                    discount_amount=0.0,
                    available=available,
                    currency=str(offers.get("priceCurrency") or "INR"),
                )
            )

        return cards


class BlinkitParser(BasePlatformParser):
    platform_id = 1
    platform_name = "Blinkit"
    card_selector = ".blinkit-product-card, [data-testid='product-card']"


class ZeptoParser(BasePlatformParser):
    platform_id = 2
    platform_name = "Zepto"
    card_selector = ".zepto-product-card, [data-testid='zepto-card']"


class InstamartParser(BasePlatformParser):
    platform_id = 3
    platform_name = "Instamart"
    card_selector = ".instamart-item-card, [data-testid='instamart-card']"


class FlipkartMinutesParser(BasePlatformParser):
    platform_id = 4
    platform_name = "Flipkart Minutes"
    card_selector = ".fm-product-tile, [data-testid='fm-card']"


PLATFORM_PARSERS: Dict[int, BasePlatformParser] = {
    1: BlinkitParser(),
    2: ZeptoParser(),
    3: InstamartParser(),
    4: FlipkartMinutesParser(),
}


def get_parser_for_platform(platform_id: int) -> BasePlatformParser:
    """Return BeautifulSoup parser instance for platform_id 1..4."""
    if platform_id not in PLATFORM_PARSERS:
        raise ValueError(f"Unsupported platform_id {platform_id}. Expected 1..4.")
    return PLATFORM_PARSERS[platform_id]
