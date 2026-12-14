import pytest

def test_compare_basic_shape(client):
    response = client.get("/api/products/1/compare")
    assert response.status_code == 200
    data = response.get_json()
    assert data["product"]["id"] == 1
    assert "prices" in data and "summary" in data and "meta" in data
    assert data["meta"]["data_source"] == "demo"


def test_compare_available_platforms_come_first(client):
    response = client.get("/api/products/1/compare")
    data = response.get_json()
    availabilities = [p["available"] for p in data["prices"]]
    # All True values must come before all False values
    assert availabilities == sorted(availabilities, key=lambda a: a is False)


def test_compare_cheapest_first_among_available(client):
    response = client.get("/api/products/1/compare")
    data = response.get_json()
    available_prices = [p["price"] for p in data["prices"] if p["available"]]
    assert available_prices == sorted(available_prices)


def test_compare_unavailable_platform_has_null_price(client):
    # Product 4 = Tata Tea, deliberately unavailable on Flipkart Minutes (id 4)
    response = client.get("/api/products/4/compare")
    assert response.status_code == 200
    data = response.get_json()
    flipkart = next(p for p in data["prices"] if p["platform_id"] == 4)
    assert flipkart["available"] is False
    assert flipkart["price"] is None


def test_compare_tie_breaking_by_platform_id(client):
    # Product 6 = Parle-G, tied at 24 on Zepto (2) and Instamart (3) -> Zepto wins
    response = client.get("/api/products/6/compare")
    assert response.status_code == 200
    data = response.get_json()
    assert data["summary"]["best_platform"] == "Zepto"
    assert data["summary"]["lowest_price"] == 24.0


def test_compare_saving_calculation(client):
    response = client.get("/api/products/1/compare")
    data = response.get_json()
    summary = data["summary"]
    if summary["lowest_price"] is not None:
        expected = round(summary["highest_price"] - summary["lowest_price"], 2)
        assert summary["potential_saving"] == expected


def test_compare_offer_attached_when_present(client):
    # Product 2 = Aashirvaad Atta, has an active offer on Blinkit (platform_id 1)
    response = client.get("/api/products/2/compare")
    data = response.get_json()
    blinkit = next(p for p in data["prices"] if p["platform_id"] == 1)
    assert blinkit["offer"] is not None
    assert blinkit["offer"]["title"] == "Flat ₹10 off"
    assert blinkit["offer"]["discount_amount"] == 10.0


def test_compare_invalid_id(client):
    response = client.get("/api/products/abc/compare")
    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "INVALID_PRODUCT_ID"


def test_compare_not_found(client):
    response = client.get("/api/products/9999/compare")
    assert response.status_code == 404
    assert response.get_json()["error"]["code"] == "PRODUCT_NOT_FOUND"


def test_basket_totals_and_budget(client):
    data = client.get("/api/basket?items=1:2,4:1&budget=300").get_json()
    # Seed data: Zepto = 2*65 + 142; Flipkart Minutes lacks product 4.
    assert data["cheapest_single_platform"]["platform"] == "Zepto"
    assert data["cheapest_single_platform"]["total"] == 272.0
    assert data["budget"]["single_platform"] == {"within_budget": True, "remaining": 28.0}
    assert data["platforms"][-1]["complete"] is False


@pytest.mark.parametrize("query", ["", "items=1:0", "items=abc", "items=1&budget=nan"])
def test_basket_invalid(client, query):
    assert client.get(f"/api/basket?{query}").status_code == 400


def test_recommendations_do_not_invent_alternatives(client):
    data = client.get("/api/products/3/recommendations").get_json()
    assert data["best_platform"] == "Zepto"
    assert data["alternatives"] == []


def test_price_drop_alerts(client):
    from app.db.connection import get_connection
    from app.services.price_monitor_service import update_price

    conn = get_connection()
    cur = conn.cursor()
    cur.execute("INSERT INTO products (id, name, brand, category, quantity, unit) "
                "VALUES (9998, 'Test Item', 'Test', 'Test', 1, 'kg')")
    conn.commit()
    try:
        for price, day in ((100, "01"), (80, "02")):
            update_price({"product_id": 9998, "platform_id": 1, "price": price,
                          "observed_at": f"2026-10-{day}T10:00:00Z"})
        alerts = client.get("/api/alerts/price-drops?product_id=9998").get_json()["alerts"]
        assert [a["drop_percent"] for a in alerts] == [20.0]
        none = client.get("/api/alerts/price-drops?product_id=9998&min_percent=25").get_json()
        assert none["alerts"] == []
    finally:
        cur.execute("DELETE FROM products WHERE id = 9998")
        conn.commit()
        conn.close()
