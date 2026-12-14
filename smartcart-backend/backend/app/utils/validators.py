"""
Validation for path/query parameters, kept separate from routes so the
rules from API_CONTRACT.md are easy to find and test in one place.
"""

from app.utils.errors import (
    empty_search_query,
    invalid_parameter,
    invalid_platform_id,
    invalid_product_id,
)


def validate_product_id(raw_id):
    """
    Validates the <id> path segment for /api/products/<id> and
    /api/products/<id>/compare.

    Contract rule (3.3): id must be a positive whole number. Anything else
    ("abc", "0", "-3", "1.5", "") raises INVALID_PRODUCT_ID - never a
    generic 404/400 from Flask.
    """
    if raw_id is None:
        raise invalid_product_id()

    text = str(raw_id).strip()

    # str.isdigit() rejects "", "-3", "1.5", "abc", " " - exactly what we want.
    if not text.isdigit():
        raise invalid_product_id()

    value = int(text)
    if value <= 0:
        raise invalid_product_id()

    return value


def validate_pagination(page_raw, per_page_raw):
    """
    Contract rule (3.2): page defaults to 1 (>= 1), per_page defaults to
    20 (1 to 50). Anything invalid raises INVALID_PARAMETER.
    """
    page = 1
    per_page = 20

    if page_raw is not None and str(page_raw).strip() != "":
        text = str(page_raw).strip()
        if not text.isdigit() or int(text) < 1:
            raise invalid_parameter("page must be a positive integer")
        page = int(text)

    if per_page_raw is not None and str(per_page_raw).strip() != "":
        text = str(per_page_raw).strip()
        if not text.isdigit() or not (1 <= int(text) <= 50):
            raise invalid_parameter("per_page must be an integer between 1 and 50")
        per_page = int(text)

    return page, per_page


def validate_search_query(q_raw, limit_raw):
    """
    Contract rule (3.4): q is required, trimmed, non-empty, max 100 chars.
    limit defaults to 20 (1 to 50).
    """
    if q_raw is None:
        raise empty_search_query()

    query = q_raw.strip()
    if query == "":
        raise empty_search_query()

    if len(query) > 100:
        raise invalid_parameter("Search query is too long")

    limit = 20
    if limit_raw is not None and str(limit_raw).strip() != "":
        text = str(limit_raw).strip()
        if not text.isdigit() or not (1 <= int(text) <= 50):
            raise invalid_parameter("limit must be an integer between 1 and 50")
        limit = int(text)

    return query, limit


def validate_optional_platform_id(raw):
    """Optional ?platform_id= filter (1-4). Missing/blank -> None."""
    if raw is None or str(raw).strip() == "":
        return None
    text = str(raw).strip()
    if not text.isdigit() or not 1 <= int(text) <= 4:
        raise invalid_platform_id()
    return int(text)


MAX_PREDICTION_DAYS = 365


def validate_optional_days(raw):
    """
    Optional ?days= forecast horizon for the prediction endpoint.
    Missing/blank -> None. Otherwise a whole number from 1 to 365
    ("0", "-1", "7.5", "x" raise INVALID_PARAMETER).
    """
    if raw is None or str(raw).strip() == "":
        return None
    text = str(raw).strip()
    if not text.isascii() or not text.isdigit():
        raise invalid_parameter("days must be a positive integer")
    value = int(text)
    if not 1 <= value <= MAX_PREDICTION_DAYS:
        raise invalid_parameter(
            f"days must be an integer between 1 and {MAX_PREDICTION_DAYS}"
        )
    return value


def validate_basket(items_raw, budget_raw):
    """items="1:2,3" (product_id[:count], count 1-99, max 30 products)."""
    items = {}
    for part in (items_raw or "").split(","):
        pid, sep, count = part.strip().partition(":")
        count = count if sep else "1"
        if not (count.isascii() and count.isdigit() and 1 <= int(count) <= 99):
            raise invalid_parameter("items must look like 1:2,3:1 (count 1 to 99)")
        pid = validate_product_id(pid)
        items[pid] = items.get(pid, 0) + int(count)
    if len(items) > 30:
        raise invalid_parameter("A basket can hold at most 30 products")
    budget = None
    if budget_raw not in (None, ""):
        budget = _positive_number(budget_raw, "budget")
    return items, budget


def validate_min_percent(raw):
    return 5.0 if raw in (None, "") else _positive_number(raw, "min_percent")


def _positive_number(raw, name):
    try:
        value = float(raw)
    except ValueError:
        value = 0
    if not 0 < value < 1e9:  # also rejects nan / inf
        raise invalid_parameter(f"{name} must be a positive number")
    return value
