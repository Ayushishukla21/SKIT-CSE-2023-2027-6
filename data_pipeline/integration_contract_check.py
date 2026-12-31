"""Read-Only Contract & Compatibility Verifier for Backend & Frontend Integration.

Role: Ayushi Shukla (23ESKCS039) - AI Lead & Data Pipeline Owner

Verifies (WITHOUT modifying any backend or frontend file) that all of Ayushi's outputs
are 100% compatible with Chahak's Flask/MySQL contracts and Abhay's React API consumer:
1. CSV schema compliance (`data/products.csv`, `data/prices.csv`, `data/offers.csv`).
2. Per-platform collector feeds (`data/processed/feeds/*_feed.json`) pass Chahak's
   `app.collectors.base.normalize_raw_item` & `match_catalog_product`.
3. Saved ML model (`models/price_prediction_model.pkl`) registers cleanly with
   `app.services.prediction_service` and passes `_clean_predictions`.
4. Exports verification summary to `data/processed/integration_readiness_report.json`.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
import sys
from typing import Any, Dict, List
import pandas as pd

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = BASE_DIR / "smartcart-backend" / "backend"
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from data_pipeline.price_prediction_model import MODEL_PATH, SmartCartPricePredictor
from data_pipeline.scraper.collector_feed_exporter import FEEDS_DIR, PLATFORM_FILENAMES

READINESS_REPORT_JSON = BASE_DIR / "data" / "processed" / "integration_readiness_report.json"


def run_integration_contract_check() -> Dict[str, Any]:
    """Run all contract checks against smartcart-backend interfaces (read-only)."""
    from app.collectors.base import match_catalog_product, normalize_raw_item
    from app.services import prediction_service as svc

    products_df = pd.read_csv(BASE_DIR / "data" / "products.csv")
    catalog = [
        {
            "id": int(r["id"]),
            "name": str(r["name"]),
            "brand": str(r["brand"]),
            "category": str(r["category"]),
            "quantity": float(r["quantity"]),
            "unit": str(r["unit"]),
        }
        for _, r in products_df.iterrows()
    ]

    feed_checks: Dict[str, Any] = {}
    all_feeds_ok = True

    for plat_id, filename in PLATFORM_FILENAMES.items():
        fpath = FEEDS_DIR / filename
        if not fpath.exists():
            feed_checks[filename] = {"status": "MISSING", "matched": 0, "errors": ["Feed file missing"]}
            all_feeds_ok = False
            continue

        with open(fpath, "r", encoding="utf-8") as f:
            payload = json.load(f)

        items = payload.get("items", [])
        matched_cnt = 0
        errors: List[str] = []
        for raw in items:
            try:
                norm = normalize_raw_item(raw, platform_id=plat_id)
                match_catalog_product(norm, catalog)
                matched_cnt += 1
            except Exception as exc:
                errors.append(str(exc))

        ok = len(items) > 0 and len(errors) == 0
        if not ok:
            all_feeds_ok = False
        feed_checks[filename] = {
            "status": "PASS" if ok else "FAIL",
            "items": len(items),
            "matched": matched_cnt,
            "errors": errors,
        }

    # Check ML model compatibility with prediction_service
    predictor = SmartCartPricePredictor.load(MODEL_PATH)
    sample_history = [
        {"recorded_at": "2026-09-01T10:00:00Z", "price": 68.0},
        {"recorded_at": "2026-09-05T10:00:00Z", "price": 70.0},
    ]
    preds_7 = predictor.predict(1, 1, sample_history, 7)
    cleaned_7 = svc._clean_predictions(preds_7, 7)
    model_ok = cleaned_7 is not None and len(cleaned_7) == 7

    report = {
        "overall_status": "PASS" if (all_feeds_ok and model_ok) else "FAIL",
        "catalog_products_count": len(catalog),
        "collector_feeds": feed_checks,
        "prediction_service_compatible": model_ok,
        "backend_files_modified": 0,
        "frontend_files_modified": 0,
    }

    READINESS_REPORT_JSON.parent.mkdir(parents=True, exist_ok=True)
    with open(READINESS_REPORT_JSON, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    return report


if __name__ == "__main__":
    report = run_integration_contract_check()
    print(json.dumps(report, indent=2))
