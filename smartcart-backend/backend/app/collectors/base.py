"""
Base collector interface and raw listing normalization for SmartCart AI.

Only permitted data sources (authorized partner/aggregator feeds or verified
local feed exports) are supported. Private app endpoints, CAPTCHA gates, and
anti-bot protections are never accessed or bypassed.
"""

from __future__ import annotations

import csv
import io
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.services.price_monitor_service import listing_matches, normalize_pincode
from app.utils.errors import ApiError

_PACK_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(kg|gm|g|ltr|litre|liter|l|ml|pcs|pc|pieces|piece)\b", re.I)

_UNIT_CANON = {
    "g": "g", "gm": "g", "gram": "g", "grams": "g",
    "kg": "kg", "kgs": "kg", "kilogram": "kg", "kilograms": "kg",
    "ml": "ml",
    "l": "L", "ltr": "L", "litre": "L", "liter": "L", "litres": "L", "liters": "L",
    "pcs": "pcs", "pc": "pcs", "piece": "pcs", "pieces": "pcs",
}


@dataclass
class CollectionBatch:
    platform_id: int
    platform_name: str
    access_status: str  # AUTHORIZED | DEMO | UNAVAILABLE
    status: str         # success | unavailable | failed
    source_mode: str    # authorized | manual | demo | unavailable
    pincode: Optional[str] = None
    raw_items: List[Dict[str, Any]] = field(default_factory=list)
    error_message: Optional[str] = None
    collected_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


def canonical_unit(raw_unit: Any) -> Optional[str]:
    if raw_unit is None:
        return None
    text = str(raw_unit).strip().lower()
    return _UNIT_CANON.get(text)


def parse_pack_size(text: Any) -> tuple[Optional[float], Optional[str]]:
    if not text:
        return None, None
    match = _PACK_RE.search(str(text))
    if not match:
        return None, None
    qty = float(match.group(1))
    unit = canonical_unit(match.group(2))
    return qty, unit


def _first_present(mapping: Dict[str, Any], *keys: str) -> Any:
    for key in keys:
        if key in mapping and mapping[key] not in (None, ""):
            return mapping[key]
    return None


def _clean_text(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "").strip())


def normalize_raw_item(
    raw: Dict[str, Any],
    platform_id: int,
    default_source: str = "authorized",
    default_pincode: Optional[str] = None,
    observed_at_fallback: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Normalizes an external feed item into a candidate record ready for
    catalog matching and `price_monitor_service.update_prices`.
    """
    if not isinstance(raw, dict):
        raise ValueError("Feed item must be an object")

    name = _clean_text(_first_present(raw, "name", "product_name", "title"))
    brand = _clean_text(_first_present(raw, "brand", "brand_name"))
    qty = _first_present(raw, "quantity", "pack_quantity")
    unit = canonical_unit(_first_present(raw, "unit", "pack_unit"))

    if qty is None or unit is None:
        pack_text = _first_present(raw, "pack_size", "size", "variant") or name
        parsed_qty, parsed_unit = parse_pack_size(pack_text)
        if qty is None:
            qty = parsed_qty
        if unit is None:
            unit = parsed_unit

    price = _first_present(raw, "price", "selling_price", "final_price", "offer_price")
    mrp = _first_present(raw, "mrp", "list_price")
    discount = _first_present(raw, "discount_amount", "discount")
    if discount is None and mrp is not None and price is not None:
        try:
            mrp_val = float(str(mrp).replace(",", "").replace("₹", "").strip())
            price_val = float(str(price).replace(",", "").replace("₹", "").strip())
            if mrp_val > price_val > 0:
                discount = round(mrp_val - price_val, 2)
        except ValueError:
            pass

    available = _first_present(raw, "available", "in_stock")
    if available is None:
        available = True

    observed_at = _first_present(raw, "observed_at", "recorded_at", "updated_at", "timestamp")
    if not observed_at:
        observed_at = observed_at_fallback or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    raw_pin = _first_present(raw, "pincode", "pin_code", "location_pincode")
    pincode = normalize_pincode(raw_pin if raw_pin is not None else default_pincode)

    source = str(_first_present(raw, "source") or default_source).strip().lower()
    currency = _clean_text(_first_present(raw, "currency") or "INR").upper()

    candidate: Dict[str, Any] = {
        "platform_id": platform_id,
        "name": name,
        "brand": brand,
        "quantity": qty,
        "unit": unit,
        "price": price,
        "available": available,
        "currency": currency,
        "observed_at": observed_at,
        "source": source,
        "pincode": pincode,
    }
    if "product_id" in raw and raw["product_id"] not in (None, ""):
        candidate["product_id"] = raw["product_id"]
    if discount is not None:
        candidate["discount_amount"] = discount
    offer_title = _first_present(raw, "offer_title", "offer")
    if offer_title:
        candidate["offer_title"] = _clean_text(offer_title)
    return candidate


def match_catalog_product(candidate: Dict[str, Any], catalog: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Matches a normalized candidate against the MySQL `products` catalog.
    Never creates duplicate products; requires unambiguous brand/pack/variant match.
    """
    if "product_id" in candidate:
        try:
            pid = int(candidate["product_id"])
        except (TypeError, ValueError):
            raise ValueError("Invalid product_id in feed item")
        by_id = {p["id"]: p for p in catalog}
        product = by_id.get(pid)
        if product is None:
            raise ValueError(f"Unknown product_id {pid}")
        if candidate.get("source") != "demo" and not listing_matches(product, candidate):
            raise ValueError(f"Listing does not match catalog product {pid}")
        return product

    matches = [p for p in catalog if listing_matches(p, candidate)]
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        raise ValueError("Ambiguous product match in catalog")
    raise ValueError("No matching product in catalog")


class PlatformCollector:
    """Base collector that reads only from configured permitted feeds."""

    platform_id: int = 0
    platform_name: str = ""
    env_prefix: str = ""
    supports_pincode: bool = True

    def _env(self, suffix: str, default: Optional[str] = None) -> Optional[str]:
        val = os.getenv(f"SMARTCART_{self.env_prefix}_{suffix}")
        if val is None or val.strip() == "":
            return default
        return val.strip()

    def is_configured(self) -> bool:
        return bool(self._env("FEED_URL") or self._env("FEED_FILE"))

    def access_status(self) -> str:
        return "AUTHORIZED" if self.is_configured() else "UNAVAILABLE"

    def collect(self, pincode: Optional[str] = None) -> CollectionBatch:
        started = datetime.now(timezone.utc)
        try:
            pin = normalize_pincode(pincode if pincode is not None else os.getenv("SMARTCART_DEFAULT_PINCODE"))
        except ApiError as err:
            return CollectionBatch(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                access_status=self.access_status(),
                status="failed",
                source_mode="unavailable",
                pincode=None,
                error_message=err.message,
                collected_at=started,
            )

        feed_url = self._env("FEED_URL")
        feed_file = self._env("FEED_FILE")
        source_mode = (self._env("SOURCE", "authorized") or "authorized").lower()
        if source_mode not in ("authorized", "manual"):
            source_mode = "authorized"

        if not feed_url and not feed_file:
            return CollectionBatch(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                access_status="UNAVAILABLE",
                status="unavailable",
                source_mode="unavailable",
                pincode=pin,
                raw_items=[],
                error_message=(
                    f"No permitted public API or authorized feed configured for {self.platform_name}. "
                    "Private endpoints and anti-bot protections are not bypassed."
                ),
                collected_at=started,
            )

        try:
            if feed_url:
                items = self._fetch_from_url(feed_url, pin)
            else:
                items = self._load_from_file(Path(feed_file))
            return CollectionBatch(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                access_status="AUTHORIZED",
                status="success",
                source_mode=source_mode,
                pincode=pin,
                raw_items=items,
                collected_at=started,
            )
        except Exception as exc:
            return CollectionBatch(
                platform_id=self.platform_id,
                platform_name=self.platform_name,
                access_status="AUTHORIZED",
                status="failed",
                source_mode=source_mode,
                pincode=pin,
                raw_items=[],
                error_message=str(exc)[:250],
                collected_at=started,
            )

    def _fetch_from_url(self, feed_url: str, pincode: Optional[str]) -> List[Dict[str, Any]]:
        parsed = urllib.parse.urlparse(feed_url)
        if parsed.scheme not in ("http", "https"):
            raise ValueError("Authorized feed URL must use http or https")

        url = feed_url
        if pincode and self.supports_pincode:
            if "{pincode}" in url:
                url = url.replace("{pincode}", urllib.parse.quote(pincode))
            else:
                sep = "&" if "?" in url else "?"
                url = f"{url}{sep}pincode={urllib.parse.quote(pincode)}"

        headers = {"User-Agent": "SmartCartAI-Monitor/1.0", "Accept": "application/json, text/csv"}
        api_key = self._env("API_KEY")
        if api_key:
            header_name = self._env("API_HEADER", "Authorization") or "Authorization"
            headers[header_name] = f"Bearer {api_key}" if header_name.lower() == "authorization" and " " not in api_key else api_key

        timeout = float(self._env("TIMEOUT_SECONDS", "10") or "10")
        req = urllib.request.Request(url, headers=headers, method="GET")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            content_type = (resp.headers.get("Content-Type") or "").lower()
            body = resp.read().decode("utf-8")

        return self._parse_payload(body, is_csv=("csv" in content_type or url.lower().endswith(".csv")))

    def _load_from_file(self, path: Path) -> List[Dict[str, Any]]:
        if not path.exists() or not path.is_file():
            raise FileNotFoundError(f"Authorized feed file not found: {path}")
        body = path.read_text(encoding="utf-8")
        return self._parse_payload(body, is_csv=(path.suffix.lower() == ".csv"))

    def _parse_payload(self, body: str, is_csv: bool = False) -> List[Dict[str, Any]]:
        if is_csv:
            return list(csv.DictReader(io.StringIO(body)))
        data = json.loads(body)
        if isinstance(data, list):
            return data
        if isinstance(data, dict):
            for key in ("items", "products", "records", "data"):
                if isinstance(data.get(key), list):
                    return data[key]
        raise ValueError("Feed payload must be a JSON array or object containing an items/records list")
