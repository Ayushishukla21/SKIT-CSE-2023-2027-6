"""
Historical price retrieval (read-only) for GET /api/products/<id>/history.

Reads the append-only `price_history` table written by
price_monitor_service. Nothing here modifies data.

Ordering (stable): recorded_at ASC, platform_id ASC, id ASC.
Unavailable observations are returned with price = null.
"""

from datetime import timezone

from mysql.connector import Error as MySQLError

from app.db.connection import get_connection
from app.services.product_service import decimal_to_money, get_product_by_id
from app.utils.errors import database_error


def _format_timestamp(dt):
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _fetch_rows(product_id, platform_id):
    conn = None
    try:
        conn = get_connection()
        cursor = conn.cursor(dictionary=True)
        sql = (
            "SELECT platform_id, price, currency, available, recorded_at, source "
            "FROM price_history WHERE product_id = %s"
        )
        params = [product_id]
        if platform_id is not None:
            sql += " AND platform_id = %s"
            params.append(platform_id)
        sql += " ORDER BY recorded_at ASC, platform_id ASC, id ASC"
        cursor.execute(sql, params)
        rows = cursor.fetchall()
        cursor.close()
        return rows
    except MySQLError:
        raise database_error()
    finally:
        if conn is not None:
            conn.close()


def get_price_drops(min_percent=5.0, product_id=None):
    """
    Platforms whose latest observation is lower than the one before it by at
    least min_percent. Both must be available and from the same source.
    """
    if product_id is not None:
        get_product_by_id(product_id)
    conn = None
    try:
        conn = get_connection()
        cursor = conn.cursor(dictionary=True)
        sql = (
            "SELECT ph.product_id, pr.name AS product_name, ph.platform_id, "
            "pl.name AS platform, ph.price, ph.available, ph.recorded_at, ph.source "
            "FROM price_history ph "
            "JOIN products pr ON pr.id = ph.product_id "
            "JOIN platforms pl ON pl.id = ph.platform_id"
        )
        params = []
        if product_id is not None:
            sql += " WHERE ph.product_id = %s"
            params.append(product_id)
        cursor.execute(sql + " ORDER BY ph.product_id, ph.platform_id, ph.recorded_at, ph.id", params)
        rows = cursor.fetchall()
        cursor.close()
    except MySQLError:
        raise database_error()
    finally:
        if conn is not None:
            conn.close()

    latest = {}
    for row in rows:
        key = (row["product_id"], row["platform_id"])
        latest[key] = (latest.get(key, (None, None))[1], row)

    alerts = []
    for (pid, platform_id), (before, now) in latest.items():
        if before is None or not (before["available"] and now["available"]):
            continue
        if before["source"] != now["source"]:
            continue
        old, new = decimal_to_money(before["price"]), decimal_to_money(now["price"])
        if old is None or new is None or old <= 0:
            continue
        percent = round((old - new) / old * 100, 2)
        if new < old and percent >= min_percent:
            alerts.append({
                "product_id": pid,
                "product_name": now.get("product_name"),
                "platform_id": platform_id,
                "platform": now.get("platform"),
                "previous_price": old,
                "current_price": new,
                "drop_amount": round(old - new, 2),
                "drop_percent": percent,
                "recorded_at": _format_timestamp(now["recorded_at"]),
                "source": now["source"],
            })
    alerts.sort(key=lambda a: -a["drop_percent"])
    return {"min_percent": min_percent, "alerts": alerts}


def get_history(product_id, platform_id=None):
    # Raises PRODUCT_NOT_FOUND / DATABASE_ERROR as needed.
    get_product_by_id(product_id)
    rows = _fetch_rows(product_id, platform_id)
    return {
        "product_id": product_id,
        "history": [
            {
                "platform_id": r["platform_id"],
                "price": decimal_to_money(r["price"]),
                "currency": r["currency"],
                "available": bool(r["available"]),
                "recorded_at": _format_timestamp(r["recorded_at"]),
                "source": r.get("source", "demo"),
            }
            for r in rows
        ],
    }
