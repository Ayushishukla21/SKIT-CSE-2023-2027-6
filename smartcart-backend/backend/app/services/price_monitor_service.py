"""
Price-monitoring data-update workflow.

Receives incoming price records (from a future scraper, a CSV, or an admin
call), validates and normalises them, then updates the CURRENT price in
`prices` and logs genuine changes in `price_history`.

Record shape (dict):
    product_id   int, required, must exist in products
    platform_id  int 1-4, required, must exist in platforms
    price        number/str, > 0 (e.g. 65, "65.00", "Rs 1,299.5"); ignored if unavailable
    available    bool / "true"/"false", default True
    currency     default "INR" (only INR supported)
    observed_at  ISO 8601 string or datetime, default = now (UTC)

Rules:
  * price is the FINAL selling price; offers are never subtracted here.
  * unavailable  ->  price NULL + available false.
  * Repeating the same data is safe: no duplicate history row. A newer
    observed_at on unchanged data only refreshes prices.updated_at
    (the price was re-confirmed then); an older observed_at is ignored as stale.
  * prices.updated_at is the observation time, never the time of a no-op call.
  * source: "demo" (default), "manual" (a person read it in the platform's app)
    or "authorized" (a feed you have permission to use). There is no scraper.
    Non-demo records need observed_at, name, brand, quantity and unit, which
    must match the catalogue product. Demo data never overwrites non-demo data.
"""

import math
import re
from datetime import datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from mysql.connector import Error as MySQLError

from app.db.connection import get_connection
from app.utils.errors import (
    ApiError,
    database_error,
    invalid_parameter,
    invalid_platform_id,
    invalid_price,
    invalid_product_id,
    product_not_found,
)

SUPPORTED_CURRENCY = "INR"
MAX_PRICE = Decimal("99999999.99")  # DECIMAL(10,2)
SOURCES = ("demo", "manual", "authorized")
MAX_CLOCK_SKEW = timedelta(minutes=5)

_UNITS = {
    "g": ("g", 1), "gm": ("g", 1), "gram": ("g", 1), "grams": ("g", 1),
    "kg": ("g", 1000), "ml": ("ml", 1), "l": ("ml", 1000), "ltr": ("ml", 1000),
    "litre": ("ml", 1000), "liter": ("ml", 1000),
    "pcs": ("pcs", 1), "pc": ("pcs", 1), "piece": ("pcs", 1), "pieces": ("pcs", 1),
}
# Words a listing title may add without changing which product it is. Anything
# else ("gold", "lite", "combo") is treated as a different variant.
_FILLER = {"pack", "packet", "pouch", "toned", "of"} | set(_UNITS)

STATUS_INSERTED = "inserted"
STATUS_UPDATED = "updated"
STATUS_UNCHANGED = "unchanged"
STATUS_STALE = "stale"


# --- normalisation / validation ---------------------------------------

def _to_positive_int(value, error_factory):
    if isinstance(value, bool) or value is None:
        raise error_factory()
    if isinstance(value, int):
        number = value
    elif isinstance(value, float):
        if not value.is_integer():
            raise error_factory()
        number = int(value)
    else:
        text = str(value).strip()
        if not text.isdigit():
            raise error_factory()
        number = int(text)
    if number <= 0:
        raise error_factory()
    return number


def normalize_product_id(value):
    return _to_positive_int(value, invalid_product_id)


def normalize_platform_id(value):
    platform_id = _to_positive_int(value, invalid_platform_id)
    if not 1 <= platform_id <= 4:
        raise invalid_platform_id()
    return platform_id


def normalize_available(value):
    if value is None:
        return True
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)) and value in (0, 1):
        return bool(value)
    text = str(value).strip().lower()
    if text in ("true", "1", "yes"):
        return True
    if text in ("false", "0", "no"):
        return False
    raise invalid_parameter("available must be true or false")


def normalize_price(value):
    """Returns Decimal rounded to 2 dp, > 0. Accepts '₹1,299.5' style input."""
    if value is None or isinstance(value, bool):
        raise invalid_price()
    if isinstance(value, float):
        if not math.isfinite(value):
            raise invalid_price()
        text = repr(value)
    else:
        text = str(value).strip()
        text = re.sub(r"^(₹|rs\.?|inr)\s*", "", text, flags=re.IGNORECASE)
        text = text.replace(",", "").strip()
    try:
        price = Decimal(text)
    except (InvalidOperation, ValueError):
        raise invalid_price()
    if not price.is_finite():
        raise invalid_price()
    price = price.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if price <= 0 or price > MAX_PRICE:
        raise invalid_price()
    return price


def normalize_currency(value):
    if value is None or str(value).strip() == "":
        return SUPPORTED_CURRENCY
    currency = str(value).strip().upper()
    if currency != SUPPORTED_CURRENCY:
        raise invalid_parameter("Only INR prices are supported")
    return currency


def normalize_observed_at(value, now=None):
    """Returns a naive UTC datetime (what the DATETIME column stores)."""
    if value is None or (isinstance(value, str) and value.strip() == ""):
        dt = now or datetime.now(timezone.utc)
    elif isinstance(value, datetime):
        dt = value
    else:
        text = str(value).strip()
        if text.endswith(("Z", "z")):
            text = text[:-1] + "+00:00"
        try:
            dt = datetime.fromisoformat(text)
        except ValueError:
            raise invalid_parameter("observed_at must be an ISO 8601 timestamp")
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    dt = dt.astimezone(timezone.utc)
    return dt.replace(tzinfo=None, microsecond=0)


def base_quantity(quantity, unit):
    """(1, "L") -> ("ml", 1000); None if it cannot be understood."""
    known = _UNITS.get(str(unit or "").strip().lower())
    try:
        amount = Decimal(str(quantity).strip())
    except InvalidOperation:
        return None
    if known is None or not amount.is_finite() or amount <= 0:
        return None
    return known[0], amount * known[1]


def _words(text):
    return re.findall(r"[a-z]+|\d+(?:\.\d+)?", str(text or "").lower())


def listing_matches(product, listing):
    """True only if a platform listing is the same brand, variant and pack size."""
    size = base_quantity(listing.get("quantity"), listing.get("unit"))
    if size is None or size != base_quantity(product["quantity"], product["unit"]):
        return False
    if _words(listing.get("brand")) != _words(product["brand"]):
        return False
    title = str(listing.get("name") or "").lower()
    # Remove the stated pack size once; any number left over means a multipack/variant.
    for number, unit in re.findall(r"(\d+(?:\.\d+)?)\s*([a-z]+)\b", title):
        if base_quantity(number, unit) == size:
            title = re.sub(rf"{re.escape(number)}\s*{unit}\b", " ", title, count=1)
            break
    wanted, found = set(_words(product["name"])), set(_words(title))
    return wanted <= found and not (found - wanted - _FILLER)


def normalize_pincode(value):
    """Validates an optional 6-digit Indian PIN code; blank/None -> None."""
    if value is None or str(value).strip() == "":
        return None
    text = str(value).strip()
    if not re.fullmatch(r"\d{6}", text):
        raise invalid_parameter("pincode must be a 6-digit number")
    return text


def validate_record(record, now=None):
    """Validates + normalises one incoming record (no DB access)."""
    if not isinstance(record, dict):
        raise invalid_parameter("Price record must be an object")

    product_id = normalize_product_id(record.get("product_id"))
    platform_id = normalize_platform_id(record.get("platform_id"))
    available = normalize_available(record.get("available"))
    currency = normalize_currency(record.get("currency"))
    pincode = normalize_pincode(record.get("pincode"))
    source = str(record.get("source") or "demo").strip().lower()
    if source not in SOURCES:
        raise invalid_parameter("source must be demo, manual or authorized")
    listing = None
    if source != "demo":
        listing = {k: record.get(k) for k in ("name", "brand", "quantity", "unit")}
        if not record.get("observed_at") or not all(listing.values()):
            raise invalid_parameter(
                "Non-demo records need observed_at, name, brand, quantity and unit"
            )
    observed_at = normalize_observed_at(record.get("observed_at"), now)
    if observed_at > normalize_observed_at(now) + MAX_CLOCK_SKEW:
        raise invalid_parameter("observed_at cannot be in the future")

    if available:
        price = normalize_price(record.get("price"))
    else:
        price = None  # unavailable => price NULL, whatever was sent

    return {
        "product_id": product_id,
        "platform_id": platform_id,
        "price": price,
        "currency": currency,
        "available": available,
        "observed_at": observed_at,
        "source": source,
        "pincode": pincode,
        "listing": listing,
    }


# --- persistence -------------------------------------------------------

def _same_price(a, b):
    if a is None or b is None:
        return a is None and b is None
    return Decimal(str(a)).quantize(Decimal("0.01")) == Decimal(str(b)).quantize(Decimal("0.01"))


def _log_history(cursor, rec, price, currency, available, recorded_at, source, pincode=None):
    if pincode is not None:
        cursor.execute(
            "INSERT INTO price_history (product_id, platform_id, price, currency, available, recorded_at, source, pincode) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
            (rec["product_id"], rec["platform_id"], price, currency, available, recorded_at, source, pincode),
        )
    else:
        cursor.execute(
            "INSERT INTO price_history (product_id, platform_id, price, currency, available, recorded_at, source) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (rec["product_id"], rec["platform_id"], price, currency, available, recorded_at, source),
        )


def _apply(conn, rec):
    cursor = conn.cursor(dictionary=True)
    try:
        columns = "id, name, brand, quantity, unit" if rec["listing"] else "id"
        cursor.execute(f"SELECT {columns} FROM products WHERE id = %s", (rec["product_id"],))
        product = cursor.fetchone()
        if product is None:
            raise product_not_found()
        if rec["listing"] and not listing_matches(product, rec["listing"]):
            raise invalid_parameter("Listing brand, variant or pack size does not match this product")
        cursor.execute("SELECT id FROM platforms WHERE id = %s", (rec["platform_id"],))
        if cursor.fetchone() is None:
            raise invalid_platform_id()

        cursor.execute(
            "SELECT price, currency, available, updated_at, source FROM prices "
            "WHERE product_id = %s AND platform_id = %s FOR UPDATE",
            (rec["product_id"], rec["platform_id"]),
        )
        current = cursor.fetchone()

        if current is None:
            if rec.get("pincode") is not None:
                cursor.execute(
                    "INSERT INTO prices (product_id, platform_id, price, currency, available, updated_at, source, pincode) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                    (rec["product_id"], rec["platform_id"], rec["price"], rec["currency"],
                     rec["available"], rec["observed_at"], rec["source"], rec["pincode"]),
                )
            else:
                cursor.execute(
                    "INSERT INTO prices (product_id, platform_id, price, currency, available, updated_at, source) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                    (rec["product_id"], rec["platform_id"], rec["price"], rec["currency"],
                     rec["available"], rec["observed_at"], rec["source"]),
                )
            status = STATUS_INSERTED
        else:
            stored_at = current["updated_at"]
            if isinstance(stored_at, str):
                stored_at = datetime.fromisoformat(stored_at)
            real_over_demo = current["source"] == "demo" and rec["source"] != "demo"
            if rec["source"] == "demo" and current["source"] != "demo":
                return STATUS_STALE
            if stored_at is not None and rec["observed_at"] < stored_at and not real_over_demo:
                return STATUS_STALE
            unchanged = (
                _same_price(current["price"], rec["price"])
                and bool(current["available"]) == rec["available"]
                and current["currency"] == rec["currency"]
                and current["source"] == rec["source"]
            )
            if unchanged:
                if stored_at is not None and rec["observed_at"] == stored_at:
                    return STATUS_UNCHANGED
                if rec.get("pincode") is not None:
                    cursor.execute(
                        "UPDATE prices SET updated_at = %s, pincode = %s WHERE product_id = %s AND platform_id = %s",
                        (rec["observed_at"], rec["pincode"], rec["product_id"], rec["platform_id"]),
                    )
                else:
                    cursor.execute(
                        "UPDATE prices SET updated_at = %s WHERE product_id = %s AND platform_id = %s",
                        (rec["observed_at"], rec["product_id"], rec["platform_id"]),
                    )
                return STATUS_UNCHANGED
            if stored_at == rec["observed_at"] and not real_over_demo:
                raise invalid_parameter("A different observation already exists at this observed_at")
            # Preserve the price being replaced if it was never logged (e.g. seeded rows).
            cursor.execute(
                "SELECT id FROM price_history WHERE product_id = %s AND platform_id = %s LIMIT 1",
                (rec["product_id"], rec["platform_id"]),
            )
            if cursor.fetchone() is None and stored_at is not None and stored_at != rec["observed_at"]:
                _log_history(cursor, rec, current["price"], current["currency"],
                             current["available"], stored_at, current["source"])
            if rec.get("pincode") is not None:
                cursor.execute(
                    "UPDATE prices SET price = %s, currency = %s, available = %s, updated_at = %s, source = %s, pincode = %s "
                    "WHERE product_id = %s AND platform_id = %s",
                    (rec["price"], rec["currency"], rec["available"], rec["observed_at"], rec["source"],
                     rec["pincode"], rec["product_id"], rec["platform_id"]),
                )
            else:
                cursor.execute(
                    "UPDATE prices SET price = %s, currency = %s, available = %s, updated_at = %s, source = %s "
                    "WHERE product_id = %s AND platform_id = %s",
                    (rec["price"], rec["currency"], rec["available"], rec["observed_at"], rec["source"],
                     rec["product_id"], rec["platform_id"]),
                )
            status = STATUS_UPDATED

        _log_history(cursor, rec, rec["price"], rec["currency"], rec["available"],
                     rec["observed_at"], rec["source"], rec.get("pincode"))
        return status
    finally:
        cursor.close()


def update_price(record, conn_factory=get_connection, now=None):
    """
    Validates and applies ONE price record in its own transaction.

    Returns {"product_id", "platform_id", "status", "price", "available", "observed_at"}
    Raises ApiError for invalid input / unknown product / database problems.
    """
    rec = validate_record(record, now)
    conn = None
    try:
        conn = conn_factory()
        try:
            status = _apply(conn, rec)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    except ApiError:
        raise
    except MySQLError:
        raise database_error()
    finally:
        if conn is not None:
            try:
                conn.close()
            except MySQLError:
                pass

    return {
        "product_id": rec["product_id"],
        "platform_id": rec["platform_id"],
        "status": status,
        "price": float(rec["price"]) if rec["price"] is not None else None,
        "available": rec["available"],
        "observed_at": rec["observed_at"].strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def update_prices(records, conn_factory=get_connection, now=None):
    """
    Applies many records. A bad record is reported in `errors` and does not
    stop the others; a database failure aborts the batch (DATABASE_ERROR).
    """
    results, errors = [], []
    for index, record in enumerate(records):
        try:
            results.append(update_price(record, conn_factory, now))
        except ApiError as err:
            if err.code == "DATABASE_ERROR":
                raise
            errors.append({"index": index, "code": err.code, "message": err.message})
    return {"results": results, "errors": errors}
