"""
Tests for enhanced budget planner, recommendation logic, and price drop alerts
against the seeded MySQL database.
"""

from app.db.connection import get_connection
from app.services.price_monitor_service import update_price


def test_basket_missing_items_savings_and_over_budget_advice(client):
    # Product 1 x 2 + Product 4 x 1, budget = 260 (over single platform 272 on Zepto)
    resp = client.get("/api/basket?items=1:2,4:1&budget=260")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["savings"]["single_vs_highest_platform"] == 16.0
    assert data["budget"]["single_platform"]["within_budget"] is False
    rec_types = {r["type"] for r in data["recommendations"]}
    assert "OPTIMAL_SINGLE_PLATFORM" in rec_types
    assert "BUDGET_QUANTITY_ADJUSTMENT" in rec_types
    incomplete = [p for p in data["platforms"] if not p["complete"]]
    assert incomplete[0]["missing_product_ids"] == [4]


def test_recommendations_metrics_and_alternatives(client):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM products WHERE id = 9997")
    cur.execute(
        "INSERT INTO products (id, name, brand, category, quantity, unit) "
        "VALUES (9997, 'Local Gluco Biscuits', 'LocalBrand', 'Snacks', 500, 'g')"
    )
    conn.commit()
    try:
        # 500g for INR 40 -> 0.08/g, cheaper per g than Parle-G 250g @ 24 (0.096/g)
        update_price({"product_id": 9997, "platform_id": 1, "price": 40, "observed_at": "2026-10-01T10:00:00Z"})
        resp = client.get("/api/products/6/recommendations")
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["best_platform"] == "Zepto"
        assert data["potential_saving"] == 2.0
        assert data["saving_percent"] == 7.69
        assert data["timing_advice"] == "INSUFFICIENT_HISTORY"
        assert any(a["product"]["id"] == 9997 for a in data["alternatives"])
    finally:
        cur.execute("DELETE FROM products WHERE id = 9997")
        conn.commit()
        cur.close()
        conn.close()


def test_price_drop_alerts_include_product_and_platform_names(client):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM products WHERE id = 9996")
    cur.execute(
        "INSERT INTO products (id, name, brand, category, quantity, unit) "
        "VALUES (9996, 'Drop Test Rice', 'TestBrand', 'Staples', 1, 'kg')"
    )
    conn.commit()
    try:
        update_price({"product_id": 9996, "platform_id": 2, "price": 100, "observed_at": "2026-10-01T10:00:00Z"})
        update_price({"product_id": 9996, "platform_id": 2, "price": 85, "observed_at": "2026-10-02T10:00:00Z"})
        resp = client.get("/api/alerts/price-drops?product_id=9996")
        assert resp.status_code == 200
        alerts = resp.get_json()["alerts"]
        assert len(alerts) == 1
        assert alerts[0]["product_name"] == "Drop Test Rice"
        assert alerts[0]["platform"] == "Zepto"
        assert alerts[0]["drop_percent"] == 15.0
    finally:
        cur.execute("DELETE FROM products WHERE id = 9996")
        conn.commit()
        cur.close()
        conn.close()
