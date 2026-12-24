"""
GET /api/products
GET /api/products/<id>
GET /api/products/search?q=<query>
GET /api/products/<id>/compare
GET /api/products/<id>/history[?platform_id=1-4]
GET /api/products/<id>/prediction[?platform_id=1-4&days=<n>]  (404 PREDICTION_UNAVAILABLE until a model is registered)

The /search route is declared before the /<raw_id> route in this file for
readability. Flask/Werkzeug already prefers the static "search" segment
over the dynamic <raw_id> segment regardless of declaration order, but
<raw_id> is still validated manually in validators.py so a bad value like
/api/products/abc returns the JSON INVALID_PRODUCT_ID error rather than a
generic 404.
"""

from flask import Blueprint, jsonify, request

from app.services import (
    collector_service,
    comparison_service,
    history_service,
    monitoring_scheduler,
    prediction_service,
    product_service,
    search_service,
)
from app.utils.validators import (
    validate_basket,
    validate_min_percent,
    validate_optional_days,
    validate_optional_platform_id,
    validate_pagination,
    validate_product_id,
    validate_search_query,
)

products_bp = Blueprint("products", __name__)


@products_bp.route("/products", methods=["GET"])
def list_products():
    page, per_page = validate_pagination(request.args.get("page"), request.args.get("per_page"))
    category = request.args.get("category") or None
    result = product_service.get_products(page, per_page, category)
    return jsonify(result), 200


@products_bp.route("/products/search", methods=["GET"])
def search_products():
    query, limit = validate_search_query(request.args.get("q"), request.args.get("limit"))
    result = search_service.search_products(query, limit)
    return jsonify(result), 200


@products_bp.route("/products/<raw_id>", methods=["GET"])
def get_product(raw_id):
    product_id = validate_product_id(raw_id)
    product = product_service.get_product_by_id(product_id)
    return jsonify({"product": product}), 200


@products_bp.route("/products/<raw_id>/compare", methods=["GET"])
def compare_product(raw_id):
    product_id = validate_product_id(raw_id)
    result = comparison_service.get_comparison(product_id)
    return jsonify(result), 200


@products_bp.route("/products/<raw_id>/history", methods=["GET"])
def product_history(raw_id):
    product_id = validate_product_id(raw_id)
    platform_id = validate_optional_platform_id(request.args.get("platform_id"))
    result = history_service.get_history(product_id, platform_id)
    return jsonify(result), 200


@products_bp.route("/products/<raw_id>/prediction", methods=["GET"])
def product_prediction(raw_id):
    product_id = validate_product_id(raw_id)
    platform_id = validate_optional_platform_id(request.args.get("platform_id"))
    result = prediction_service.get_prediction(
        product_id, platform_id, validate_optional_days(request.args.get("days"))
    )
    return jsonify(result), 200


@products_bp.route("/products/<raw_id>/recommendations", methods=["GET"])
def product_recommendations(raw_id):
    product_id = validate_product_id(raw_id)
    return jsonify(comparison_service.get_recommendations(product_id)), 200


@products_bp.route("/basket", methods=["GET"])
def basket():
    items, budget = validate_basket(request.args.get("items"), request.args.get("budget"))
    return jsonify(comparison_service.get_basket(items, budget)), 200


@products_bp.route("/alerts/price-drops", methods=["GET"])
def price_drops():
    raw_id = request.args.get("product_id")
    product_id = validate_product_id(raw_id) if raw_id else None
    min_percent = validate_min_percent(request.args.get("min_percent"))
    return jsonify(history_service.get_price_drops(min_percent, product_id)), 200


@products_bp.route("/monitoring/status", methods=["GET"])
def monitoring_status():
    status = collector_service.get_monitoring_status()
    status["scheduler"] = monitoring_scheduler.scheduler.status()
    return jsonify(status), 200
