"""
Collector orchestration and monitoring status service.

Connects permitted platform collectors (`app/collectors`) to the transactional
price-monitoring pipeline (`price_monitor_service`), deduplicates batches,
tracks per-platform collection status in MySQL, and handles partial or failed
runs gracefully.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from mysql.connector import Error as MySQLError

from app.collectors.base import match_catalog_product, normalize_raw_item
from app.collectors.platforms import build_default_collectors
from app.db.connection import get_connection
from app.services import price_monitor_service
from app.utils.errors import database_error, invalid_platform_id

logger = logging.getLogger(__name__)


def _format_ts(dt: Any) -> Optional[str]:
    if dt is None:
        return None
    if isinstance(dt, str):
        return dt
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _load_catalog(conn_factory=get_connection) -> List[Dict[str, Any]]:
    conn = None
    try:
        conn = conn_factory()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT id, name, brand, category, quantity, unit FROM products ORDER BY id ASC")
        rows = cursor.fetchall()
        cursor.close()
        return rows
    except MySQLError:
        raise database_error()
    finally:
        if conn is not None:
            conn.close()


def _record_run(
    conn_factory,
    platform_id: int,
    pincode: Optional[str],
    access_status: str,
    source_mode: str,
    status: str,
    seen: int,
    applied: int,
    unchanged: int,
    rejected: int,
    error_message: Optional[str],
    started_at: datetime,
    finished_at: datetime,
) -> None:
    started_naive = started_at.astimezone(timezone.utc).replace(tzinfo=None, microsecond=0)
    finished_naive = finished_at.astimezone(timezone.utc).replace(tzinfo=None, microsecond=0)
    err_short = (error_message or "")[:250] or None

    conn = None
    try:
        conn = conn_factory()
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO collection_runs
                (platform_id, pincode, source_mode, status, records_seen,
                 records_applied, records_unchanged, records_rejected,
                 error_message, started_at, finished_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                platform_id, pincode, source_mode, status, seen,
                applied, unchanged, rejected, err_short, started_naive, finished_naive,
            ),
        )
        cursor.execute(
            """
            INSERT INTO platform_collection_status
                (platform_id, access_status, last_status, last_pincode,
                 last_run_at, last_success_at, last_error, records_applied)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                access_status = VALUES(access_status),
                last_status = VALUES(last_status),
                last_pincode = VALUES(last_pincode),
                last_run_at = VALUES(last_run_at),
                last_success_at = IF(VALUES(last_status) = 'success', VALUES(last_run_at), last_success_at),
                last_error = VALUES(last_error),
                records_applied = VALUES(records_applied)
            """,
            (
                platform_id,
                access_status,
                status,
                pincode,
                finished_naive,
                finished_naive if status == "success" else None,
                err_short,
                applied,
            ),
        )
        conn.commit()
        cursor.close()
    except MySQLError:
        logger.warning("Could not persist collection run audit for platform %s", platform_id)
    finally:
        if conn is not None:
            conn.close()


def run_collection(
    platform_id: Optional[int] = None,
    pincode: Optional[str] = None,
    collectors: Optional[Dict[int, Any]] = None,
    conn_factory=get_connection,
    now: Optional[datetime] = None,
) -> Dict[str, Any]:
    """
    Runs permitted data collection across all platforms (or one platform_id),
    normalizes and matches listings against the catalog, applies non-duplicate
    updates via `price_monitor_service`, and logs per-platform collection status.
    """
    if pincode is not None:
        pincode = price_monitor_service.normalize_pincode(pincode)

    active_collectors = collectors if collectors is not None else build_default_collectors()
    if platform_id is not None:
        if platform_id not in active_collectors:
            raise invalid_platform_id()
        targets = [active_collectors[platform_id]]
    else:
        targets = [active_collectors[pid] for pid in sorted(active_collectors)]

    catalog = _load_catalog(conn_factory=conn_factory)
    platform_summaries: List[Dict[str, Any]] = []

    for collector in targets:
        started_at = now or datetime.now(timezone.utc)
        batch = collector.collect(pincode=pincode)
        finished_at = datetime.now(timezone.utc)

        if batch.status != "success":
            _record_run(
                conn_factory,
                batch.platform_id,
                batch.pincode,
                batch.access_status,
                batch.source_mode,
                batch.status,
                0, 0, 0, 0,
                batch.error_message,
                started_at,
                finished_at,
            )
            platform_summaries.append({
                "platform_id": batch.platform_id,
                "platform": batch.platform_name,
                "access_status": batch.access_status,
                "status": batch.status,
                "source_mode": batch.source_mode,
                "pincode": batch.pincode,
                "records_seen": 0,
                "records_applied": 0,
                "records_unchanged": 0,
                "records_rejected": 0,
                "errors": [],
                "message": batch.error_message,
            })
            continue

        # Normalize, match to catalog, and deduplicate within this batch.
        deduped: Dict[tuple, Dict[str, Any]] = {}
        prep_errors: List[Dict[str, Any]] = []
        fallback_ts = started_at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        for idx, raw in enumerate(batch.raw_items):
            try:
                candidate = normalize_raw_item(
                    raw,
                    platform_id=batch.platform_id,
                    default_source=batch.source_mode,
                    default_pincode=batch.pincode,
                    observed_at_fallback=fallback_ts,
                )
                product = match_catalog_product(candidate, catalog)
                candidate["product_id"] = product["id"]
                key = (product["id"], batch.platform_id, str(candidate["observed_at"]))
                deduped[key] = candidate
            except Exception as exc:
                prep_errors.append({"index": idx, "code": "INVALID_PARAMETER", "message": str(exc)})

        outcome = price_monitor_service.update_prices(
            list(deduped.values()),
            conn_factory=conn_factory,
            now=started_at,
        )
        applied = sum(
            1 for r in outcome["results"]
            if r["status"] in (price_monitor_service.STATUS_INSERTED, price_monitor_service.STATUS_UPDATED)
        )
        unchanged = sum(
            1 for r in outcome["results"]
            if r["status"] in (price_monitor_service.STATUS_UNCHANGED, price_monitor_service.STATUS_STALE)
        )
        all_errors = prep_errors + outcome["errors"]
        rejected = len(all_errors)
        finished_at = datetime.now(timezone.utc)

        _record_run(
            conn_factory,
            batch.platform_id,
            batch.pincode,
            batch.access_status,
            batch.source_mode,
            "success",
            len(batch.raw_items),
            applied,
            unchanged,
            rejected,
            None,
            started_at,
            finished_at,
        )

        platform_summaries.append({
            "platform_id": batch.platform_id,
            "platform": batch.platform_name,
            "access_status": batch.access_status,
            "status": "success",
            "source_mode": batch.source_mode,
            "pincode": batch.pincode,
            "records_seen": len(batch.raw_items),
            "records_applied": applied,
            "records_unchanged": unchanged,
            "records_rejected": rejected,
            "errors": all_errors,
            "message": None,
        })

    return {
        "pincode": pincode,
        "ran_at": (now or datetime.now(timezone.utc)).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "platforms": platform_summaries,
    }


def get_monitoring_status(limit_runs: int = 10, conn_factory=get_connection) -> Dict[str, Any]:
    """Returns per-platform collection status and recent run history."""
    collectors = build_default_collectors()
    conn = None
    try:
        conn = conn_factory()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT pl.id AS platform_id, pl.name AS platform,
                   s.access_status, s.last_status, s.last_pincode,
                   s.last_run_at, s.last_success_at, s.last_error, s.records_applied
            FROM platforms pl
            LEFT JOIN platform_collection_status s ON s.platform_id = pl.id
            ORDER BY pl.id ASC
            """
        )
        status_rows = cursor.fetchall()

        cursor.execute(
            """
            SELECT r.id, r.platform_id, pl.name AS platform, r.pincode,
                   r.source_mode, r.status, r.records_seen, r.records_applied,
                   r.records_unchanged, r.records_rejected, r.error_message,
                   r.started_at, r.finished_at
            FROM collection_runs r
            JOIN platforms pl ON pl.id = r.platform_id
            ORDER BY r.started_at DESC, r.id DESC
            LIMIT %s
            """,
            (limit_runs,),
        )
        run_rows = cursor.fetchall()

        cursor.execute(
            """
            SELECT source, COUNT(*) AS count
            FROM prices
            GROUP BY source
            """
        )
        source_counts = {row["source"]: int(row["count"]) for row in cursor.fetchall()}
        cursor.close()
    except MySQLError:
        raise database_error()
    finally:
        if conn is not None:
            conn.close()

    platforms_out = []
    for row in status_rows:
        pid = row["platform_id"]
        collector = collectors.get(pid)
        configured = collector.is_configured() if collector else False
        access_status = "AUTHORIZED" if configured else (row.get("access_status") or "UNAVAILABLE")
        platforms_out.append({
            "platform_id": pid,
            "platform": row["platform"],
            "access_status": access_status,
            "configured": configured,
            "last_status": row.get("last_status") or "unavailable",
            "last_pincode": row.get("last_pincode"),
            "last_run_at": _format_ts(row.get("last_run_at")),
            "last_success_at": _format_ts(row.get("last_success_at")),
            "last_error": row.get("last_error"),
            "records_applied": int(row.get("records_applied") or 0),
        })

    runs_out = [
        {
            "id": r["id"],
            "platform_id": r["platform_id"],
            "platform": r["platform"],
            "pincode": r["pincode"],
            "source_mode": r["source_mode"],
            "status": r["status"],
            "records_seen": r["records_seen"],
            "records_applied": r["records_applied"],
            "records_unchanged": r["records_unchanged"],
            "records_rejected": r["records_rejected"],
            "error_message": r["error_message"],
            "started_at": _format_ts(r["started_at"]),
            "finished_at": _format_ts(r["finished_at"]),
        }
        for r in run_rows
    ]

    return {
        "platforms": platforms_out,
        "recent_runs": runs_out,
        "price_sources": source_counts,
    }
