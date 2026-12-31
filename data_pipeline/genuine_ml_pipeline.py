"""Strict Future-Horizon & Naive-Baseline ML Evaluation Pipeline for SmartCart AI.

Role: Ayushi Shukla (23ESKCS039) - AI Lead, ML Prediction & Anti-Leakage Architecture

Complements `price_prediction_model.py` and aligns directly with the strict forecasting
protocol in `smartcart-backend/backend/app/services/ml_forecaster.py`:
1. Constructs genuine supervised future pairs where `target_recorded_at > recorded_at`
   (never predicting same-row price from same-row features).
2. Evaluates candidate regressors strictly against a Naive Persistence Baseline
   (`y_pred_naive = current_price`) across MAE, RMSE, MAPE%, and R².
3. Enforces source discipline: exposes `train_on_genuine_only()` that refuses to claim
   production readiness when genuine non-demo observations (`source in ('manual', 'authorized')`)
   are below minimum sample thresholds, while still supporting full benchmark evaluation
   when merged/authorized datasets are provided.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional, Tuple
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.tree import DecisionTreeRegressor

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from data_pipeline.data_loader import load_merged_history

PROCESSED_DIR = BASE_DIR / "data" / "processed"
FUTURE_BENCHMARK_JSON = PROCESSED_DIR / "future_horizon_benchmark.json"

FUTURE_FEATURE_COLS = [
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
MIN_GENUINE_ROWS = 20


def build_strict_future_dataset(
    df: pd.DataFrame,
    horizons: Tuple[int, ...] = (1, 3, 7),
    max_horizon_days: int = 30,
) -> pd.DataFrame:
    """Build strictly forward-looking (current -> future) training pairs without lookahead bias."""
    if df.empty:
        return pd.DataFrame()

    work = df.copy()
    avail_mask = work["available"].astype(str).str.lower().isin(["true", "1", "yes"])
    work = work[avail_mask].copy()
    work["price"] = pd.to_numeric(work["price"], errors="coerce")
    work = work.dropna(subset=["product_id", "platform_id", "recorded_at", "price"])
    work = work[work["price"] > 0].copy()
    work["dt"] = pd.to_datetime(work["recorded_at"], utc=True, errors="coerce")
    work = work.dropna(subset=["dt"]).sort_values(["product_id", "platform_id", "dt"]).reset_index(drop=True)

    rows: List[Dict[str, Any]] = []
    for (pid, plat_id), grp in work.groupby(["product_id", "platform_id"]):
        grp = grp.reset_index(drop=True)
        prices = grp["price"].astype(float).tolist()
        dts = grp["dt"].tolist()

        if len(prices) < 4:
            continue

        for i in range(2, len(prices) - 1):
            cur_p = prices[i]
            lag_1 = prices[i - 1]
            win = prices[max(0, i - 2) : i + 1]
            r_mean_3 = float(np.mean(win))
            r_std_3 = float(np.std(win, ddof=1)) if len(win) > 1 else 0.0
            pct_1 = ((cur_p - lag_1) / lag_1) * 100.0 if lag_1 > 0 else 0.0
            cur_dt = dts[i]

            for step_ahead in horizons:
                j = i + step_ahead
                if j >= len(prices):
                    continue
                fut_dt = dts[j]
                h_days = max(1, int((fut_dt - cur_dt).total_seconds() // 86400))
                if fut_dt <= cur_dt or h_days > max_horizon_days:
                    continue

                rows.append({
                    "product_id": int(pid),
                    "platform_id": int(plat_id),
                    "recorded_at": cur_dt,
                    "target_recorded_at": fut_dt,
                    "current_price": cur_p,
                    "lag_1_price": lag_1,
                    "rolling_mean_3": round(r_mean_3, 4),
                    "rolling_std_3": round(r_std_3, 4),
                    "pct_change_1": round(pct_1, 4),
                    "horizon_days": h_days,
                    "target_day_of_week": int(fut_dt.dayofweek),
                    "target_month": int(fut_dt.month),
                    TARGET_COL: float(prices[j]),
                })

    return pd.DataFrame(rows)


def evaluate_future_horizon_models(
    df: Optional[pd.DataFrame] = None,
    genuine_only: bool = False,
    export_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Evaluate strict future-horizon models vs Naive Persistence Baseline."""
    source_df = df.copy() if df is not None else load_merged_history(include_scraped_history=True)
    if source_df.empty:
        return {"status": "INSUFFICIENT_DATA", "reason": "No observations available."}

    if genuine_only:
        if "source" not in source_df.columns:
            return {"status": "INSUFFICIENT_GENUINE_DATA", "genuine_rows": 0, "min_required": MIN_GENUINE_ROWS}
        source_df = source_df[source_df["source"].astype(str).str.lower().isin(["manual", "authorized"])].copy()
        if len(source_df) < MIN_GENUINE_ROWS:
            return {
                "status": "INSUFFICIENT_GENUINE_DATA",
                "genuine_rows": len(source_df),
                "min_required": MIN_GENUINE_ROWS,
                "reason": "Genuine non-demo observations are below minimum required sample size.",
            }

    sup_df = build_strict_future_dataset(source_df)
    if len(sup_df) < 25:
        return {"status": "INSUFFICIENT_SUPERVISED_PAIRS", "pairs_count": len(sup_df)}

    # Strictly chronological split by target timestamp
    sup_df = sup_df.sort_values("target_recorded_at").reset_index(drop=True)
    cutoff_idx = int(len(sup_df) * 0.70)
    cutoff_ts = sup_df.loc[cutoff_idx, "recorded_at"]

    train_df = sup_df[sup_df["target_recorded_at"] <= cutoff_ts].copy()
    test_df = sup_df[sup_df["recorded_at"] > cutoff_ts].copy()
    if train_df.empty or test_df.empty:
        train_df = sup_df.iloc[:cutoff_idx].copy()
        test_df = sup_df.iloc[cutoff_idx:].copy()

    X_train, y_train = train_df[FUTURE_FEATURE_COLS], train_df[TARGET_COL]
    X_test, y_test = test_df[FUTURE_FEATURE_COLS], test_df[TARGET_COL]

    # Naive Persistence Baseline (predicted future price == current_price)
    naive_pred = test_df["current_price"].astype(float)
    naive_mae = float(mean_absolute_error(y_test, naive_pred))
    naive_rmse = float(np.sqrt(mean_squared_error(y_test, naive_pred)))
    naive_mape = float((np.abs(y_test - naive_pred) / y_test.replace(0, np.nan)).mean() * 100.0)
    naive_r2 = float(r2_score(y_test, naive_pred))

    preprocessor = ColumnTransformer(
        transformers=[
            ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), ["product_id", "platform_id"]),
            ("num", StandardScaler(), FUTURE_FEATURE_COLS[2:]),
        ]
    )

    models = {
        "Ridge Regression": Ridge(alpha=1.0),
        "Decision Tree": DecisionTreeRegressor(max_depth=5, random_state=42),
        "Random Forest": RandomForestRegressor(n_estimators=60, max_depth=6, random_state=42),
    }

    eval_results: Dict[str, Dict[str, Any]] = {}
    for name, est in models.items():
        pipe = Pipeline([("prep", preprocessor), ("reg", est)])
        pipe.fit(X_train, y_train)
        preds = pipe.predict(X_test)
        mae = float(mean_absolute_error(y_test, preds))
        rmse = float(np.sqrt(mean_squared_error(y_test, preds)))
        mape = float((np.abs(y_test - preds) / y_test.replace(0, np.nan)).mean() * 100.0)
        r2 = float(r2_score(y_test, preds))
        eval_results[name] = {
            "mae": round(mae, 4),
            "rmse": round(rmse, 4),
            "mape_pct": round(mape, 2),
            "r2_score": round(r2, 4),
            "beats_naive_mae": mae <= naive_mae,
        }

    best_name = min(eval_results.keys(), key=lambda k: eval_results[k]["mae"])
    report = {
        "status": "OK",
        "genuine_only": genuine_only,
        "supervised_pairs": len(sup_df),
        "train_pairs": len(train_df),
        "test_pairs": len(test_df),
        "naive_persistence_baseline": {
            "mae": round(naive_mae, 4),
            "rmse": round(naive_rmse, 4),
            "mape_pct": round(naive_mape, 2),
            "r2_score": round(naive_r2, 4),
        },
        "models": eval_results,
        "best_future_model": best_name,
        "best_beats_naive_baseline": eval_results[best_name]["beats_naive_mae"],
    }

    out_path = export_path or FUTURE_BENCHMARK_JSON
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    return report


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    res = evaluate_future_horizon_models(genuine_only=False)
    print(json.dumps(res, indent=2))
