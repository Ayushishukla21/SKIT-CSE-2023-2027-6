from datetime import timezone

from mysql.connector import Error as MySQLError

from app.db.connection import get_connection
from app.services import history_service
from app.services.price_monitor_service import _words, base_quantity
from app.services.product_service import decimal_to_money, get_product_by_id, get_products
from app.utils.errors import database_error


def _format_timestamp(dt):
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _fetch_price_and_offer_rows(product_id):
    conn = None
    try:
        conn = get_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute(
            """
            SELECT pr.platform_id, pl.name AS platform, pr.price, pr.currency,
                   pr.available, pr.updated_at, pr.source
            FROM prices pr
            JOIN platforms pl ON pl.id = pr.platform_id
            WHERE pr.product_id = %s
            """,
            (product_id,),
        )
        price_rows = cursor.fetchall()

        cursor.execute(
            """
            SELECT platform_id, title, description, discount_amount
            FROM offers
            WHERE product_id = %s AND is_active = TRUE
            """,
            (product_id,),
        )
        offer_rows = cursor.fetchall()
        cursor.close()
        return price_rows, offer_rows
    except MySQLError:
        raise database_error()
    finally:
        if conn is not None:
            conn.close()


def _data_source(sources):
    """"demo", "manual", "authorized", or "mixed" when platforms differ."""
    found = set(sources)
    if not found:
        return "demo"
    return found.pop() if len(found) == 1 else "mixed"


def get_basket(items, budget=None):
    """
    items: {product_id: count}. Totals use current listed prices only (no
    offers or delivery fees). A platform wins only if it has every item.
    """
    platforms, platform_found, split, sources, missing = {}, {}, [], [], []
    for product_id, count in items.items():
        product = get_product_by_id(product_id)
        rows, _ = _fetch_price_and_offer_rows(product_id)
        priced = [r for r in rows if r["available"] and r["price"] is not None]
        for r in priced:
            pid = r["platform_id"]
            entry = platforms.setdefault(pid, {
                "platform_id": pid, "platform": r["platform"],
                "total": 0.0, "items_found": 0})
            entry["total"] = round(entry["total"] + float(r["price"]) * count, 2)
            entry["items_found"] += 1
            platform_found.setdefault(pid, set()).add(product_id)
            sources.append(r.get("source", "demo"))
        if not priced:
            missing.append(product_id)
            continue
        best = min(priced, key=lambda r: (r["price"], r["platform_id"]))
        split.append({
            "product_id": product_id, "name": product["name"], "count": count,
            "platform_id": best["platform_id"], "platform": best["platform"],
            "unit_price": float(best["price"]),
            "line_total": round(float(best["price"]) * count, 2)})

    all_ids = list(items.keys())
    for pid, entry in platforms.items():
        entry["complete"] = entry["items_found"] == len(items)
        missing_for_plat = [item_id for item_id in all_ids if item_id not in platform_found.get(pid, set())]
        entry["missing_product_ids"] = missing_for_plat
        entry["missing_count"] = len(missing_for_plat)

    ranked = sorted(platforms.values(),
                    key=lambda e: (not e["complete"], e["total"], e["platform_id"]))
    complete_ranked = [e for e in ranked if e["complete"]]
    cheapest = complete_ranked[0] if complete_ranked else None
    highest_complete = complete_ranked[-1] if complete_ranked else None
    split_total = None if missing else round(sum(i["line_total"] for i in split), 2)

    single_vs_highest = (
        round(highest_complete["total"] - cheapest["total"], 2)
        if cheapest and highest_complete else None
    )
    split_vs_single = (
        round(cheapest["total"] - split_total, 2)
        if cheapest is not None and split_total is not None else None
    )

    recommendations = []
    if cheapest and single_vs_highest and single_vs_highest > 0:
        recommendations.append({
            "type": "OPTIMAL_SINGLE_PLATFORM",
            "message": (
                f"Order all items on {cheapest['platform']} for INR {cheapest['total']:.2f} "
                f"to save INR {single_vs_highest:.2f} vs {highest_complete['platform']}."
            ),
            "saving_amount": single_vs_highest,
        })
    elif not cheapest:
        recommendations.append({
            "type": "INCOMPLETE_SINGLE_PLATFORM",
            "message": "No single platform has every requested item in stock.",
            "saving_amount": None,
        })

    if split_vs_single is not None and split_vs_single > 0:
        recommendations.append({
            "type": "MULTI_PLATFORM_SPLIT",
            "message": (
                f"Splitting your basket across platforms lowers the total to INR {split_total:.2f}, "
                f"saving an extra INR {split_vs_single:.2f}."
            ),
            "saving_amount": split_vs_single,
        })

    if missing:
        recommendations.append({
            "type": "UNAVAILABLE_ITEMS",
            "message": f"Items unavailable on all platforms: {missing}.",
            "saving_amount": None,
        })

    result = {
        "platforms": ranked,
        "cheapest_single_platform": cheapest,
        "split_basket": {"items": split, "total": split_total,
                         "unavailable_product_ids": missing},
        "savings": {
            "single_vs_highest_platform": single_vs_highest,
            "split_vs_cheapest_single": split_vs_single,
        },
        "recommendations": recommendations,
        "meta": {"data_source": _data_source(sources)},
    }
    if budget is not None:
        def check(total):
            if total is None:
                return None
            return {"within_budget": total <= budget, "remaining": round(budget - total, 2)}
        single_budget = check(cheapest["total"] if cheapest else None)
        split_budget = check(split_total)
        result["budget"] = {
            "amount": budget,
            "single_platform": single_budget,
            "split_basket": split_budget,
        }
        if single_budget and not single_budget["within_budget"]:
            if split_budget and split_budget["within_budget"]:
                recommendations.append({
                    "type": "BUDGET_SPLIT_RECOVERY",
                    "message": (
                        f"Single-platform basket exceeds budget of INR {budget:.2f}, "
                        f"but split basket (INR {split_total:.2f}) fits within budget."
                    ),
                    "saving_amount": split_vs_single,
                })
            elif split:
                top_line = max(split, key=lambda i: i["line_total"])
                trim_saving = top_line["unit_price"]
                recommendations.append({
                    "type": "BUDGET_QUANTITY_ADJUSTMENT",
                    "message": (
                        f"Over budget by INR {abs(single_budget['remaining']):.2f}. "
                        f"Reducing {top_line['name']} by 1 unit saves INR {trim_saving:.2f}."
                    ),
                    "saving_amount": trim_saving,
                })
    return result


def _unit_price(price, product):
    size = base_quantity(product["quantity"], product["unit"])
    return None if size is None else (size[0], float(price) / float(size[1]))


def get_recommendations(product_id, limit=5):
    """
    Best current platform for this product, how it compares with its recorded
    low/average, and cheaper-per-unit alternatives (same category, shared product
    word, comparable unit). Empty when the catalogue has no real alternative.
    """
    comparison = get_comparison(product_id)
    product, summary = comparison["product"], comparison["summary"]

    # Determine the source of the best current platform so mixed-source products
    # still compare against matching-source history without mixing demo and real.
    price_rows, _ = _fetch_price_and_offer_rows(product_id)
    avail_rows = [r for r in price_rows if r["available"] and r["price"] is not None]
    if avail_rows:
        best_row = min(avail_rows, key=lambda r: (r["price"], r["platform_id"]))
        primary_source = best_row.get("source", "demo")
    else:
        primary_source = comparison["meta"]["data_source"]

    history = history_service.get_history(product_id)["history"]
    priced = [h["price"] for h in history
          if primary_source != "demo"
          and h["available"]
          and h["price"] is not None
          and h["source"] == primary_source]
    low = min(priced) if len(priced) >= 2 else None
    hist_avg = round(sum(priced) / len(priced), 2) if len(priced) >= 2 else None

    lowest_price = summary["lowest_price"]
    highest_price = summary["highest_price"]
    potential_saving = summary["potential_saving"]
    saving_percent = (
        round((potential_saving / highest_price) * 100, 2)
        if potential_saving is not None and highest_price
        else None
    )

    if lowest_price is None:
        timing_advice = "UNAVAILABLE"
    elif low is not None and lowest_price <= low:
        timing_advice = "AT_RECORDED_LOW"
    elif hist_avg is not None and lowest_price < hist_avg:
        timing_advice = "BELOW_AVERAGE"
    elif hist_avg is not None and lowest_price > hist_avg:
        timing_advice = "ABOVE_AVERAGE"
    elif hist_avg is not None:
        timing_advice = "STABLE"
    else:
        timing_advice = "INSUFFICIENT_HISTORY"

    alternatives = []
    own = _unit_price(lowest_price, product) if lowest_price is not None else None
    if own:
        def kind(p):
            return set(_words(p["name"])) - set(_words(p["brand"]))

        page, pages = 1, 1
        while page <= pages:
            batch = get_products(page, 50, product["category"])
            pages = batch["pagination"]["total_pages"]
            page += 1
            for other in batch["products"]:
                if other["id"] == product_id or not kind(other) & kind(product):
                    continue
                other_comp = get_comparison(other["id"])
                other_summary = other_comp["summary"]
                other_source = other_comp["meta"]["data_source"]
                if primary_source != "demo" and other_source == "demo":
                    continue
                if other_summary["lowest_price"] is None:
                    continue
                unit = _unit_price(other_summary["lowest_price"], other)
                if unit and unit[0] == own[0] and unit[1] < own[1]:
                    alternatives.append({
                        "product": other,
                        "lowest_price": other_summary["lowest_price"],
                        "best_platform": other_summary["best_platform"],
                        "unit_saving_percent": round((own[1] - unit[1]) / own[1] * 100, 2),
                        "data_source": other_source,
                    })
    alternatives.sort(key=lambda a: -a["unit_saving_percent"])

    return {
        "product": product,
        "best_platform": summary["best_platform"],
        "lowest_price": lowest_price,
        "highest_price": highest_price,
        "potential_saving": potential_saving,
        "saving_percent": saving_percent,
        "recorded_low": low,
        "historical_average": hist_avg,
        "at_recorded_low": (None if low is None or lowest_price is None
                            else lowest_price <= low),
        "timing_advice": timing_advice,
        "alternatives": alternatives[:limit],
        "meta": comparison["meta"],
    }


def get_comparison(product_id):
    # Raises PRODUCT_NOT_FOUND / DATABASE_ERROR as needed.
    product = get_product_by_id(product_id)

    price_rows, offer_rows = _fetch_price_and_offer_rows(product_id)

    offers_by_platform = {
        row["platform_id"]: {
            "title": row["title"],
            "description": row["description"],
            "discount_amount": decimal_to_money(row["discount_amount"]),
        }
        for row in offer_rows
    }

    entries = []
    for row in price_rows:
        entries.append(
            {
                "platform_id": row["platform_id"],
                "platform": row["platform"],
                "price": decimal_to_money(row["price"]),
                "currency": row["currency"],
                "available": bool(row["available"]),
                "offer": offers_by_platform.get(row["platform_id"]),
                "updated_at": row["updated_at"],
                "source": row.get("source", "demo"),
            }
        )

    # Ordering rule (API_CONTRACT.md 3.5):
    #   1. Available platforms first, cheapest -> most expensive.
    #   2. Ties broken by platform_id ascending.
    #   3. Unavailable platforms last, ordered by platform_id.
    available_entries = [e for e in entries if e["available"] and e["price"] is not None]
    unavailable_entries = [e for e in entries if e not in available_entries]

    available_entries.sort(key=lambda e: (e["price"], e["platform_id"]))
    unavailable_entries.sort(key=lambda e: e["platform_id"])

    ordered = available_entries + unavailable_entries

    # Summary rule: only available prices count.
    if available_entries:
        lowest_price = available_entries[0]["price"]
        highest_price = max(e["price"] for e in available_entries)
        potential_saving = round(highest_price - lowest_price, 2)
        # available_entries is already sorted by (price, platform_id) asc,
        # so the first entry is automatically the tie-break winner.
        best_platform = available_entries[0]["platform"]
    else:
        lowest_price = None
        highest_price = None
        potential_saving = None
        best_platform = None

    timestamps = [e["updated_at"] for e in entries if e["updated_at"] is not None]
    last_updated = _format_timestamp(max(timestamps)) if timestamps else None

    prices_out = [
        {
            "platform_id": e["platform_id"],
            "platform": e["platform"],
            "price": e["price"],
            "currency": e["currency"],
            "available": e["available"],
            "offer": e["offer"],
        }
        for e in ordered
    ]

    return {
        "product": product,
        "prices": prices_out,
        "summary": {
            "lowest_price": lowest_price,
            "highest_price": highest_price,
            "potential_saving": potential_saving,
            "best_platform": best_platform,
        },
        "meta": {
            "data_source": _data_source(e["source"] for e in entries),
            "last_updated": last_updated,
        },
    }
