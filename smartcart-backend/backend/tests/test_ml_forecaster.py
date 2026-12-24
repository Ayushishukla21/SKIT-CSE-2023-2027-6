"""
Tests for leakage-free ML forecasting validation, baseline comparison,
honest rejection of demo/insufficient data, and prediction_service integration.
"""

from datetime import datetime, timedelta, timezone

import pandas as pd
import pytest

from app.services import ml_forecaster, prediction_service
from app.utils.errors import product_not_found


def _make_history(source="authorized", days=22):
    start = datetime(2026, 10, 1, 10, 0, tzinfo=timezone.utc)
    rows = []
    for pid, base in ((1, 65.0), (2, 260.0)):
        for d in range(days):
            ts = (start + timedelta(days=d)).strftime("%Y-%m-%dT%H:%M:%SZ")
            # Smooth realistic trajectory
            price = round(base + (d % 5) * 0.5 + (0.1 * d), 2)
            rows.append({
                "product_id": pid,
                "platform_id": 1,
                "price": price,
                "available": True,
                "recorded_at": ts,
                "source": source,
            })
    return pd.DataFrame(rows)


def test_demo_data_rejected_for_training():
    demo_df = _make_history(source="demo", days=20)
    with pytest.raises(ValueError, match="Demo/simulated"):
        ml_forecaster.build_forecasting_dataset(demo_df)


def test_insufficient_real_data_returns_unavailable(tmp_path):
    small_df = _make_history(source="authorized", days=4)
    outcome = ml_forecaster.train_and_evaluate(
        small_df,
        model_path=tmp_path / "model.joblib",
        meta_path=tmp_path / "meta.json",
        save=True,
    )
    assert outcome["status"] == "INSUFFICIENT_REAL_DATA"
    assert outcome["validation_passed"] is False
    assert not (tmp_path / "model.joblib").exists()
    assert ml_forecaster.load_validated_model(tmp_path / "model.joblib", tmp_path / "meta.json") is None


def test_genuine_data_trains_leakage_free_and_integrates(tmp_path, client, monkeypatch):
    real_df = _make_history(source="authorized", days=24)
    samples = ml_forecaster.build_forecasting_dataset(real_df)
    assert not samples.empty
    assert (samples["target_recorded_at_dt"] > samples["recorded_at_dt"]).all()

    train_df, test_df = ml_forecaster.split_chronologically(samples)
    ml_forecaster.verify_no_data_leakage(train_df, test_df)

    model_path = tmp_path / "validated_price_model.joblib"
    meta_path = tmp_path / "validated_model_metadata.json"
    outcome = ml_forecaster.train_and_evaluate(real_df, model_path=model_path, meta_path=meta_path, save=True)
    assert outcome["status"] == "TRAINED"
    assert outcome["validation_passed"] is True
    assert outcome["metadata"]["trained_on_real_data"] is True
    assert outcome["metadata"]["leakage_checked"] is True
    assert "baseline_persistence" in outcome["metadata"]
    assert outcome["metadata"]["best_model"] in outcome["metadata"]["models_evaluated"]

    loaded = ml_forecaster.load_validated_model(model_path, meta_path)
    assert loaded is not None

    try:
        prediction_service.set_model(loaded)
        monkeypatch.setattr(
            prediction_service,
            "get_product_by_id",
            lambda pid: {"id": pid} if pid == 1 else (_ for _ in ()).throw(product_not_found()),
        )

        # Demo-only history must STILL yield 404 PREDICTION_UNAVAILABLE for a real-data model.
        monkeypatch.setattr(
            prediction_service,
            "_history",
            lambda pid, plat: [
                {"platform_id": 1, "price": 68.0, "available": True, "recorded_at": "2026-10-01T10:00:00Z", "source": "demo"},
                {"platform_id": 1, "price": 67.0, "available": True, "recorded_at": "2026-10-05T10:00:00Z", "source": "demo"},
            ],
        )
        demo_resp = client.get("/api/products/1/prediction?platform_id=1&days=7")
        assert demo_resp.status_code == 404
        assert demo_resp.get_json()["error"]["code"] == "PREDICTION_UNAVAILABLE"

        # Genuine authorized history produces valid 7-day forecast.
        monkeypatch.setattr(
            prediction_service,
            "_history",
            lambda pid, plat: [
                {"platform_id": 1, "price": 65.5, "available": True, "recorded_at": "2026-10-20T10:00:00Z", "source": "authorized"},
                {"platform_id": 1, "price": 66.2, "available": True, "recorded_at": "2026-10-21T10:00:00Z", "source": "authorized"},
                {"platform_id": 1, "price": 66.8, "available": True, "recorded_at": "2026-10-22T10:00:00Z", "source": "authorized"},
            ],
        )
        real_resp = client.get("/api/products/1/prediction?platform_id=1&days=7")
        assert real_resp.status_code == 200
        body = real_resp.get_json()
        assert body["product_id"] == 1
        assert body["platform_id"] == 1
        assert body["current_price"] == 66.8
        assert len(body["predictions"]) == 7
        assert all(p["predicted_price"] > 0 for p in body["predictions"])
    finally:
        prediction_service.set_model(None)
