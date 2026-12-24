"""
Leakage-free ML price forecasting pipeline for SmartCart AI.

Design rules:
1. Trains ONLY on genuine non-demo historical observations (`source != 'demo'`).
   Demo/simulated prices are never used as proof of forecasting performance.
2. Predicts strictly future observed prices (`target_recorded_at > recorded_at`),
   never same-row prices.
3. Enforces chronological train/test splits with non-overlapping target windows
   so no future target leaks into training or evaluation.
4. Evaluates against a naive persistence baseline (MAE, RMSE, MAPE, R2) and
   TimeSeriesSplit cross-validation.
5. Only registers a model with `prediction_service` when genuine historical data
   is sufficient and validation passes; otherwise `prediction_service` stays
   unregistered and returns `404 PREDICTION_UNAVAILABLE`.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import joblib
import numpy as np
import pandas as pd
from mysql.connector import Error as MySQLError
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import TimeSeriesSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.tree import DecisionTreeRegressor

from app.db.connection import get_connection
from app.services import prediction_service
from app.utils.errors import database_error

logger = logging.getLogger(__name__)

BACKEND_DIR = Path(__file__).resolve().parents[2]
DEFAULT_MODEL_PATH = BACKEND_DIR / "models" / "validated_price_model.joblib"
DEFAULT_META_PATH = BACKEND_DIR / "models" / "validated_model_metadata.json"

FEATURE_COLS = [
    "product_id",
    "platform_id",
    "current_price",
    "lag_1_price",
    "rolling_mean_3",
    "rolling_std_3",
    "pct_change_1",
    "horizon_days",
    "target_day_of_week",
    "target_month",
]
TARGET_COL = "target_price"

MIN_TRAINING_ROWS = 20
MIN_TEST_ROWS = 5
MAX_HORIZON_DAYS = 30


def fetch_genuine_history(conn_factory=get_connection) -> pd.DataFrame:
    """
    Loads genuine non-demo historical observations from MySQL `price_history`.
    Simulated / demo rows (`source = 'demo'`) are strictly excluded.
    """
    conn = None
    try:
        conn = conn_factory()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT product_id, platform_id, price, available, recorded_at, source
            FROM price_history
            WHERE source IN ('authorized', 'manual')
              AND available = TRUE
              AND price IS NOT NULL
              AND price > 0
            ORDER BY product_id ASC, platform_id ASC, recorded_at ASC, id ASC
            """
        )
        rows = cursor.fetchall()
        cursor.close()
    except MySQLError:
        raise database_error()
    finally:
        if conn is not None:
            conn.close()

    if not rows:
        return pd.DataFrame(columns=["product_id", "platform_id", "price", "available", "recorded_at", "source"])
    df = pd.DataFrame(rows)
    df["price"] = df["price"].astype(float)
    return df


def build_forecasting_dataset(
    history_df: pd.DataFrame,
    max_horizon_days: int = MAX_HORIZON_DAYS,
) -> pd.DataFrame:
    """
    Converts genuine chronological price history into leakage-free supervised
    samples where every target comes strictly from a future observation.
    """
    if history_df is None or history_df.empty:
        return pd.DataFrame()

    df = history_df.copy()
    if "source" in df.columns:
        demo_mask = df["source"].astype(str).str.strip().str.lower() == "demo"
        if demo_mask.any():
            raise ValueError("Demo/simulated rows cannot be used to train the forecasting model")

    if "available" in df.columns:
        avail_mask = df["available"].astype(str).str.lower().isin(["true", "1", "yes"])
        df = df[avail_mask].copy()

    df["price"] = pd.to_numeric(df["price"], errors="coerce")
    df = df.dropna(subset=["product_id", "platform_id", "price", "recorded_at"])
    df = df[df["price"] > 0].copy()
    df["recorded_at_dt"] = pd.to_datetime(df["recorded_at"], utc=True, errors="coerce")
    df = df.dropna(subset=["recorded_at_dt"])

    samples: List[Dict[str, Any]] = []
    for (pid, plat_id), group in df.groupby(["product_id", "platform_id"]):
        grp = group.sort_values("recorded_at_dt").reset_index(drop=True)
        if len(grp) < 3:
            continue

        prices = grp["price"].tolist()
        times = grp["recorded_at_dt"].tolist()

        # Require at least one prior lag point (index >= 1) so lag_1_price is real.
        for i in range(1, len(grp) - 1):
            curr_price = float(prices[i])
            lag_1 = float(prices[i - 1])
            window = [float(p) for p in prices[max(0, i - 2): i + 1]]
            roll_mean = float(np.mean(window))
            roll_std = float(np.std(window)) if len(window) >= 2 else 0.0
            pct_chg = (curr_price - lag_1) / lag_1 if lag_1 > 0 else 0.0
            t_obs = times[i]

            for j in range(i + 1, len(grp)):
                t_fut = times[j]
                horizon_days = (t_fut - t_obs).total_seconds() / 86400.0
                if horizon_days <= 0 or horizon_days > max_horizon_days:
                    continue
                samples.append({
                    "product_id": int(pid),
                    "platform_id": int(plat_id),
                    "recorded_at_dt": t_obs,
                    "target_recorded_at_dt": t_fut,
                    "current_price": curr_price,
                    "lag_1_price": lag_1,
                    "rolling_mean_3": roll_mean,
                    "rolling_std_3": roll_std,
                    "pct_change_1": pct_chg,
                    "horizon_days": round(horizon_days, 4),
                    "target_day_of_week": int(t_fut.dayofweek),
                    "target_month": int(t_fut.month),
                    TARGET_COL: float(prices[j]),
                })

    if not samples:
        return pd.DataFrame()
    return pd.DataFrame(samples).sort_values(["recorded_at_dt", "target_recorded_at_dt"]).reset_index(drop=True)


def verify_no_data_leakage(train_df: pd.DataFrame, test_df: pd.DataFrame) -> None:
    """Raises AssertionError if target leakage or temporal overlap exists."""
    assert TARGET_COL not in FEATURE_COLS
    assert "target_recorded_at_dt" not in FEATURE_COLS
    assert (train_df["target_recorded_at_dt"] > train_df["recorded_at_dt"]).all()
    assert (test_df["target_recorded_at_dt"] > test_df["recorded_at_dt"]).all()
    if not train_df.empty and not test_df.empty:
        assert train_df["target_recorded_at_dt"].max() <= test_df["recorded_at_dt"].min(), (
            "Temporal leakage: training target timestamps overlap test observation window"
        )


def split_chronologically(
    samples_df: pd.DataFrame,
    test_ratio: float = 0.25,
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """
    Splits samples chronologically so every training sample's target timestamp
    precedes every test sample's observation timestamp (zero forward leakage).
    """
    sorted_df = samples_df.sort_values(["target_recorded_at_dt", "recorded_at_dt"]).reset_index(drop=True)
    split_idx = max(1, int(len(sorted_df) * (1.0 - test_ratio)))
    cutoff = sorted_df.iloc[split_idx - 1]["target_recorded_at_dt"]

    train_df = sorted_df[sorted_df["target_recorded_at_dt"] <= cutoff].copy()
    test_df = sorted_df[sorted_df["recorded_at_dt"] >= cutoff].copy()

    if len(train_df) >= MIN_TRAINING_ROWS and len(test_df) >= MIN_TEST_ROWS:
        verify_no_data_leakage(train_df, test_df)
    return train_df, test_df


def _build_preprocessor() -> ColumnTransformer:
    return ColumnTransformer(
        transformers=[
            ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), ["product_id", "platform_id"]),
            (
                "num",
                StandardScaler(),
                [
                    "current_price",
                    "lag_1_price",
                    "rolling_mean_3",
                    "rolling_std_3",
                    "pct_change_1",
                    "horizon_days",
                    "target_day_of_week",
                    "target_month",
                ],
            ),
        ]
    )


def _evaluate_predictions(y_true: np.ndarray, y_pred: np.ndarray) -> Dict[str, float]:
    mae = float(mean_absolute_error(y_true, y_pred))
    rmse = float(np.sqrt(mean_squared_error(y_true, y_pred)))
    denom = np.where(y_true == 0, np.nan, y_true)
    mape = float(np.nanmean(np.abs(y_true - y_pred) / denom) * 100.0)
    r2 = float(r2_score(y_true, y_pred)) if len(y_true) >= 2 and np.std(y_true) > 0 else 0.0
    return {
        "mae": round(mae, 4),
        "rmse": round(rmse, 4),
        "mape_pct": round(mape, 2),
        "r2_score": round(r2, 4),
    }


def _candidate_factories() -> Dict[str, Any]:
    return {
        "Ridge": lambda: Ridge(alpha=1.0),
        "DecisionTree": lambda: DecisionTreeRegressor(max_depth=4, min_samples_leaf=2, random_state=42),
        "RandomForest": lambda: RandomForestRegressor(n_estimators=50, max_depth=5, min_samples_leaf=2, random_state=42),
    }


class GenuinePriceForecaster:
    """
    Predictor compatible with `prediction_service.set_model(...)`.
    Marks `requires_real_data = True` so it never predicts on demo-only history.
    """

    available_periods: Tuple[int, ...] = (7, 30)
    requires_real_data: bool = True

    def __init__(self, pipeline: Pipeline, metadata: Dict[str, Any]) -> None:
        self.pipeline = pipeline
        self.metadata = metadata

    def predict(
        self,
        product_id: int,
        platform_id: int,
        history: List[Dict[str, Any]],
        days: int = 7,
    ) -> List[Dict[str, Any]]:
        if days not in self.available_periods:
            raise ValueError(f"days must be one of {self.available_periods}")
        if not history or len(history) < 2:
            raise ValueError("At least 2 historical price observations are required")

        prices = [float(obs["price"]) for obs in history]
        curr_price = prices[-1]
        lag_1 = prices[-2]
        if curr_price <= 0 or lag_1 <= 0:
            raise ValueError("Prices must be positive")

        window = prices[-3:]
        roll_mean = float(np.mean(window))
        roll_std = float(np.std(window)) if len(window) >= 2 else 0.0
        pct_chg = (curr_price - lag_1) / lag_1

        ts_raw = str(history[-1]["recorded_at"]).strip()
        if ts_raw.endswith(("Z", "z")):
            ts_raw = ts_raw[:-1] + "+00:00"
        last_dt = datetime.fromisoformat(ts_raw)
        if last_dt.tzinfo is None:
            last_dt = last_dt.replace(tzinfo=timezone.utc)

        rows = []
        dates = []
        for ahead in range(1, days + 1):
            fut_dt = last_dt + timedelta(days=ahead)
            dates.append((ahead, fut_dt.strftime("%Y-%m-%d")))
            rows.append({
                "product_id": int(product_id),
                "platform_id": int(platform_id),
                "current_price": curr_price,
                "lag_1_price": lag_1,
                "rolling_mean_3": roll_mean,
                "rolling_std_3": roll_std,
                "pct_change_1": pct_chg,
                "horizon_days": float(ahead),
                "target_day_of_week": fut_dt.weekday(),
                "target_month": fut_dt.month,
            })

        preds = self.pipeline.predict(pd.DataFrame(rows)[FEATURE_COLS])
        out = []
        for (ahead, date_str), pred in zip(dates, preds):
            val = round(float(pred), 2)
            if not np.isfinite(val) or val <= 0:
                raise ValueError("Model generated invalid price")
            out.append({"date": date_str, "days_ahead": ahead, "predicted_price": val})
        return out


def train_and_evaluate(
    history_df: pd.DataFrame,
    model_path: Optional[Path] = None,
    meta_path: Optional[Path] = None,
    save: bool = True,
) -> Dict[str, Any]:
    """
    Validates genuine historical data, builds leakage-free lag/horizon features,
    evaluates candidates on chronological split + TimeSeriesSplit CV against
    a naive persistence baseline, and saves only if validation passes.
    """
    samples_df = build_forecasting_dataset(history_df)
    if len(samples_df) < MIN_TRAINING_ROWS + MIN_TEST_ROWS:
        return {
            "status": "INSUFFICIENT_REAL_DATA",
            "validation_passed": False,
            "samples": int(len(samples_df)),
            "required_samples": MIN_TRAINING_ROWS + MIN_TEST_ROWS,
            "message": (
                "Insufficient genuine non-demo historical observations for reliable ML training; "
                "prediction endpoint remains PREDICTION_UNAVAILABLE."
            ),
        }

    train_df, test_df = split_chronologically(samples_df)
    if len(train_df) < MIN_TRAINING_ROWS or len(test_df) < MIN_TEST_ROWS:
        return {
            "status": "INSUFFICIENT_REAL_DATA",
            "validation_passed": False,
            "train_rows": int(len(train_df)),
            "test_rows": int(len(test_df)),
            "message": (
                "Chronological split without target-window leakage left too few samples; "
                "prediction endpoint remains PREDICTION_UNAVAILABLE."
            ),
        }

    verify_no_data_leakage(train_df, test_df)

    X_train, y_train = train_df[FEATURE_COLS], train_df[TARGET_COL].to_numpy(dtype=float)
    X_test, y_test = test_df[FEATURE_COLS], test_df[TARGET_COL].to_numpy(dtype=float)

    baseline_metrics = _evaluate_predictions(y_test, test_df["current_price"].to_numpy(dtype=float))

    evaluations: Dict[str, Dict[str, float]] = {}
    pipelines: Dict[str, Pipeline] = {}
    for name, factory in _candidate_factories().items():
        pipe = Pipeline([("preprocessor", _build_preprocessor()), ("regressor", factory())])
        pipe.fit(X_train, y_train)
        y_pred = pipe.predict(X_test)
        evaluations[name] = _evaluate_predictions(y_test, y_pred)
        pipelines[name] = pipe

    best_name = min(evaluations, key=lambda n: evaluations[n]["mae"])
    best_metrics = evaluations[best_name]

    # Walk-forward CV on chronological order
    cv_maes = []
    n_splits = min(4, max(2, len(samples_df) // 25))
    tscv = TimeSeriesSplit(n_splits=n_splits)
    X_all, y_all = samples_df[FEATURE_COLS], samples_df[TARGET_COL].to_numpy(dtype=float)
    for tr_idx, te_idx in tscv.split(X_all):
        cv_pipe = Pipeline([("preprocessor", _build_preprocessor()), ("regressor", _candidate_factories()[best_name]())])
        cv_pipe.fit(X_all.iloc[tr_idx], y_all[tr_idx])
        cv_pred = cv_pipe.predict(X_all.iloc[te_idx])
        cv_maes.append(float(mean_absolute_error(y_all[te_idx], cv_pred)))

    # Sanity gate: reject models that perform markedly worse than naive persistence.
    validation_passed = best_metrics["mae"] <= max(baseline_metrics["mae"] * 1.15, baseline_metrics["mae"] + 0.5)

    final_pipe = Pipeline([("preprocessor", _build_preprocessor()), ("regressor", _candidate_factories()[best_name]())])
    final_pipe.fit(X_all, y_all)

    metadata: Dict[str, Any] = {
        "trained_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "trained_on_real_data": True,
        "leakage_checked": True,
        "validation_passed": bool(validation_passed),
        "samples": int(len(samples_df)),
        "train_rows": int(len(train_df)),
        "test_rows": int(len(test_df)),
        "features": FEATURE_COLS,
        "target": TARGET_COL,
        "baseline_persistence": baseline_metrics,
        "models_evaluated": evaluations,
        "best_model": best_name,
        "cv_folds": int(n_splits),
        "cv_mae_mean": round(float(np.mean(cv_maes)), 4),
        "available_periods": list(GenuinePriceForecaster.available_periods),
    }

    if not validation_passed:
        return {
            "status": "VALIDATION_FAILED",
            "validation_passed": False,
            "metadata": metadata,
            "message": "No candidate model cleared the persistence baseline validation gate.",
        }

    if save:
        m_path = model_path or DEFAULT_MODEL_PATH
        mt_path = meta_path or DEFAULT_META_PATH
        m_path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(final_pipe, m_path)
        mt_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    return {
        "status": "TRAINED",
        "validation_passed": True,
        "predictor": GenuinePriceForecaster(final_pipe, metadata),
        "metadata": metadata,
    }


def load_validated_model(
    model_path: Optional[Path] = None,
    meta_path: Optional[Path] = None,
) -> Optional[GenuinePriceForecaster]:
    """
    Loads a saved forecasting model ONLY if metadata verifies it was trained on
    genuine non-demo data, passed leakage checks, and passed validation.
    """
    m_path = model_path or DEFAULT_MODEL_PATH
    mt_path = meta_path or DEFAULT_META_PATH
    if not m_path.exists() or not mt_path.exists():
        return None
    try:
        metadata = json.loads(mt_path.read_text(encoding="utf-8"))
        if not (
            metadata.get("trained_on_real_data") is True
            and metadata.get("leakage_checked") is True
            and metadata.get("validation_passed") is True
        ):
            logger.warning("Model metadata failed validation flags; keeping prediction unavailable")
            return None
        pipeline = joblib.load(m_path)
        return GenuinePriceForecaster(pipeline, metadata)
    except Exception:
        logger.exception("Could not load validated ML model; keeping prediction unavailable")
        return None


def register_startup_model(
    model_path: Optional[Path] = None,
    meta_path: Optional[Path] = None,
) -> bool:
    """Registers a validated real-data model if available; returns True if registered."""
    model = load_validated_model(model_path=model_path, meta_path=meta_path)
    if model is None:
        return False
    prediction_service.set_model(model)
    logger.info("Validated real-data price forecasting model registered (%s)", model.metadata.get("best_model"))
    return True
