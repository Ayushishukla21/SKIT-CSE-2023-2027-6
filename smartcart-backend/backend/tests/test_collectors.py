"""
Tests for permitted platform collectors, normalization, pincode handling,
collector orchestration, monitoring scheduler, and GET /api/monitoring/status.
"""

import json
import sqlite3
from datetime import datetime, timezone

import pytest

from app.collectors.base import match_catalog_product, normalize_raw_item
from app.collectors.platforms import BlinkitCollector, build_default_collectors
from app.services import collector_service
from app.services.monitoring_scheduler import MonitoringScheduler
from app.services.price_monitor_service import normalize_pincode
from app.utils.errors import ApiError

SCHEMA = """
CREATE TABLE platforms (id INTEGER PRIMARY KEY, name TEXT);
CREATE TABLE products (id INTEGER PRIMARY KEY, name TEXT, brand TEXT, category TEXT, quantity TEXT, unit TEXT);
CREATE TABLE prices (
    id INTEGER PRIMARY KEY AUTOINCREMENT, product_id INT, platform_id INT,
    price TEXT NULL, currency TEXT, available INT, updated_at TEXT, source TEXT DEFAULT 'demo',
    pincode TEXT NULL, UNIQUE (product_id, platform_id));
CREATE TABLE price_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT, product_id INT, platform_id INT,
    price TEXT NULL, currency TEXT, available INT, recorded_at TEXT, source TEXT DEFAULT 'demo',
    pincode TEXT NULL, UNIQUE (product_id, platform_id, recorded_at));
CREATE TABLE platform_collection_status (
    platform_id INTEGER PRIMARY KEY, access_status TEXT, last_status TEXT,
    last_pincode TEXT, last_run_at TEXT, last_success_at TEXT, last_error TEXT, records_applied INT);
CREATE TABLE collection_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT, platform_id INT, pincode TEXT,
    source_mode TEXT, status TEXT, records_seen INT, records_applied INT,
    records_unchanged INT, records_rejected INT, error_message TEXT,
    started_at TEXT, finished_at TEXT);
INSERT INTO platforms VALUES (1,'Blinkit'),(2,'Zepto'),(3,'Instamart'),(4,'Flipkart Minutes');
INSERT INTO products VALUES
    (1,'Amul Taaza Milk','Amul','Dairy','1','L'),
    (2,'Aashirvaad Atta','Aashirvaad','Staples','5','kg');
"""


def test_unconfigured_collectors_report_unavailable(monkeypatch):
    for prefix in ("BLINKIT", "ZEPTO", "INSTAMART", "FLIPKART_MINUTES"):
        monkeypatch.delenv(f"SMARTCART_{prefix}_FEED_URL", raising=False)
        monkeypatch.delenv(f"SMARTCART_{prefix}_FEED_FILE", raising=False)

    collectors = build_default_collectors()
    for pid, collector in collectors.items():
        batch = collector.collect(pincode="302017")
        assert batch.platform_id == pid
        assert batch.access_status == "UNAVAILABLE"
        assert batch.status == "unavailable"
        assert batch.raw_items == []
        assert batch.pincode == "302017"


def test_normalize_raw_item_and_catalog_match():
    catalog = [
        {"id": 1, "name": "Amul Taaza Milk", "brand": "Amul", "quantity": 1, "unit": "L"},
        {"id": 2, "name": "Aashirvaad Atta", "brand": "Aashirvaad", "quantity": 5, "unit": "kg"},
    ]
    raw = {
        "product_name": "  Amul Taaza Toned Milk 1 Litre ",
        "brand": "Amul",
        "selling_price": "₹64.50",
        "mrp": "68.00",
        "in_stock": True,
        "observed_at": "2026-11-20T10:00:00Z",
    }
    cand = normalize_raw_item(raw, platform_id=1, default_pincode="302017")
    assert cand["quantity"] == 1.0
    assert cand["unit"] == "L"
    assert cand["discount_amount"] == 3.5
    assert cand["pincode"] == "302017"
    matched = match_catalog_product(cand, catalog)
    assert matched["id"] == 1


def test_invalid_pincode_rejected():
    with pytest.raises(ApiError) as err:
        normalize_pincode("3020")
    assert err.value.code == "INVALID_PARAMETER"


def test_authorized_feed_file_collection_and_dedup(tmp_path, monkeypatch):
    feed = tmp_path / "blinkit_feed.json"
    feed.write_text(
        json.dumps([
            {
                "name": "Amul Taaza Milk 1 L",
                "brand": "Amul",
                "quantity": 1000,
                "unit": "ml",
                "price": "66.00",
                "available": True,
                "observed_at": "2026-11-21T10:00:00Z",
            },
            # Duplicate same product & timestamp in same batch -> deduped cleanly
            {
                "name": "Amul Taaza Milk 1 L",
                "brand": "Amul",
                "quantity": 1,
                "unit": "L",
                "price": "66.00",
                "available": True,
                "observed_at": "2026-11-21T10:00:00Z",
            },
            # Mismatched variant -> rejected without breaking batch
            {
                "name": "Amul Gold Milk 1 L",
                "brand": "Amul",
                "quantity": 1,
                "unit": "L",
                "price": "75.00",
                "available": True,
                "observed_at": "2026-11-21T10:00:00Z",
            },
        ]),
        encoding="utf-8",
    )
    monkeypatch.setenv("SMARTCART_BLINKIT_FEED_FILE", str(feed))

    raw_db = sqlite3.connect(":memory:")
    raw_db.row_factory = sqlite3.Row
    raw_db.executescript(SCHEMA)

    class _Cur:
        def __init__(self, c):
            self._c = c
        def execute(self, sql, params=()):
            sql = sql.replace("%s", "?").replace(" FOR UPDATE", "")
            params = tuple(
                p.strftime("%Y-%m-%d %H:%M:%S") if isinstance(p, datetime)
                else str(p) if hasattr(p, "as_tuple") else p
                for p in params
            )
            self._c.execute(sql, params)
        def fetchone(self):
            r = self._c.fetchone()
            return dict(r) if r is not None else None
        def fetchall(self):
            return [dict(r) for r in self._c.fetchall()]
        def close(self):
            self._c.close()

    class _Conn:
        def cursor(self, dictionary=False):
            return _Cur(raw_db.cursor())
        def commit(self):
            raw_db.commit()
        def rollback(self):
            raw_db.rollback()
        def close(self):
            pass

    recorded = []
    monkeypatch.setattr(collector_service, "_record_run", lambda *a, **kw: recorded.append(a))

    summary = collector_service.run_collection(
        platform_id=1,
        pincode="302017",
        collectors={1: BlinkitCollector()},
        conn_factory=lambda: _Conn(),
        now=datetime(2026, 11, 21, 10, 5, 0, tzinfo=timezone.utc),
    )

    p1 = summary["platforms"][0]
    assert p1["status"] == "success"
    assert p1["access_status"] == "AUTHORIZED"
    assert p1["records_seen"] == 3
    assert p1["records_applied"] == 1
    assert p1["records_rejected"] == 1
    assert len(recorded) == 1

    price_row = dict(raw_db.execute("SELECT price, source, pincode FROM prices WHERE product_id=1 AND platform_id=1").fetchone())
    assert price_row["price"] == "66.00"
    assert price_row["source"] == "authorized"
    assert price_row["pincode"] == "302017"
    assert raw_db.execute("SELECT COUNT(*) FROM price_history").fetchone()[0] == 1


def test_scheduler_handles_failures_and_runs_cleanly():
    calls = []

    def flaky_runner(**kwargs):
        calls.append(kwargs)
        if len(calls) == 1:
            raise RuntimeError("temporary feed outage")
        return {"platforms": []}

    sched = MonitoringScheduler(runner=flaky_runner)
    assert sched.run_once(pincode="302017") is None
    assert sched.status()["last_error"] == "temporary feed outage"
    assert sched.run_once(pincode="302017") == {"platforms": []}
    assert sched.status()["last_error"] is None
    assert sched.status()["cycles_completed"] == 1


def test_monitoring_status_endpoint_against_mysql(client):
    resp = client.get("/api/monitoring/status")
    assert resp.status_code == 200
    data = resp.get_json()
    assert len(data["platforms"]) == 4
    assert all(p["access_status"] == "UNAVAILABLE" for p in data["platforms"])
    assert "scheduler" in data
    assert "price_sources" in data
