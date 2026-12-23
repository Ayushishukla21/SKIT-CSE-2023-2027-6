"""Automated Price Drift Detection & Champion-Challenger ML Retraining Engine.

Role: Ayushi Shukla (23ESKCS039) - AI Lead, ML Prediction & MLOps Automation

Capabilities:
1. Check statistical price drift between newly accumulated scraped observations and the
   baseline historical training distribution.
2. Retrain Scikit-learn regression models on merged validated history (`load_merged_history()`).
3. Perform Champion-Challenger evaluation against current `models/model_metadata.json` metrics.
4. Maintain traceable model version audit log in `models/model_versions.json`.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.pipeline import Pipeline
from sklearn.tree import DecisionTreeRegressor

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from data_pipeline.data_loader import HISTORICAL_CLEAN_CSV, SCRAPED_HISTORY_CSV, load_merged_history
from data_pipeline.price_prediction_model import (
    FEATURE_COLS,
    METADATA_PATH,
    MODEL_PATH,
    PRODUCT_QUANTITIES,
    SmartCartPricePredictor,
    TARGET_COL,
    build_preprocessor,
    evaluate_per_product_performance,
    run_time_series_cv,
    split_chronologically,
    train_and_compare_models,
)

MODELS_DIR = BASE_DIR / "models"
VERSIONS_PATH = MODELS_DIR / "model_versions.json"


class ModelRetrainer:
    """Monitors new data accumulation & price drift and executes safe ML retraining."""

    def __init__(
        self,
        drift_pct_threshold: float = 5.0,
        min_new_rows_for_retrain: int = 1,
    ) -> None:
        self.drift_pct_threshold = float(drift_pct_threshold)
        self.min_new_rows_for_retrain = int(min_new_rows_for_retrain)

    def check_data_drift(
        self,
        baseline_df: Optional[pd.DataFrame] = None,
        scraped_hist_df: Optional[pd.DataFrame] = None,
    ) -> Dict[str, Any]:
        """Compare scraped price distributions against historical training baseline."""
        if baseline_df is None and HISTORICAL_CLEAN_CSV.exists():
            baseline_df = pd.read_csv(HISTORICAL_CLEAN_CSV)
        if scraped_hist_df is None and SCRAPED_HISTORY_CSV.exists():
            scraped_hist_df = pd.read_csv(SCRAPED_HISTORY_CSV)

        if baseline_df is None or baseline_df.empty or scraped_hist_df is None or scraped_hist_df.empty:
            return {
                "drift_detected": False,
                "new_observations_count": 0 if scraped_hist_df is None else len(scraped_hist_df),
                "max_mean_shift_pct": 0.0,
                "shifted_pairs": [],
            }

        b_avail = baseline_df[baseline_df["available"].astype(str).str.lower().isin(["true", "1", "yes"])]
        s_avail = scraped_hist_df[scraped_hist_df["available"].astype(str).str.lower().isin(["true", "1", "yes"])]

        base_means = b_avail.groupby(["product_id", "platform_id"])["price"].mean().to_dict()
        shifted_pairs: List[Dict[str, Any]] = []
        max_shift = 0.0

        for (pid, plat_id), grp in s_avail.groupby(["product_id", "platform_id"]):
            key = (int(pid), int(plat_id))
            base_mean = base_means.get(key)
            cur_prices = grp["price"].dropna().astype(float)
            if base_mean and base_mean > 0 and not cur_prices.empty:
                new_mean = float(cur_prices.mean())
                shift_pct = round(abs((new_mean - base_mean) / base_mean) * 100, 2)
                max_shift = max(max_shift, shift_pct)
                if shift_pct >= self.drift_pct_threshold:
                    shifted_pairs.append({
                        "product_id": key[0],
                        "platform_id": key[1],
                        "baseline_mean": round(float(base_mean), 2),
                        "new_mean": round(new_mean, 2),
                        "shift_pct": shift_pct,
                    })

        return {
            "drift_detected": len(shifted_pairs) > 0,
            "new_observations_count": len(scraped_hist_df),
            "max_mean_shift_pct": round(max_shift, 2),
            "shifted_pairs": shifted_pairs,
        }

    def _prepare_training_frame(self, df: pd.DataFrame) -> pd.DataFrame:
        work = df.copy()
        if "available" in work.columns:
            avail_mask = work["available"].astype(str).str.lower().isin(["true", "1", "yes"])
            work = work[avail_mask].copy()

        work[TARGET_COL] = pd.to_numeric(work["price"], errors="coerce")
        work = work.dropna(subset=["product_id", "platform_id", "recorded_at", TARGET_COL])
        work = work[work[TARGET_COL] > 0].copy()
        work["recorded_at_dt"] = pd.to_datetime(work["recorded_at"], errors="coerce", utc=True)
        work = work.dropna(subset=["recorded_at_dt"])
        work["day_of_week"] = work["recorded_at_dt"].dt.dayofweek
        work["month"] = work["recorded_at_dt"].dt.month
        work["quantity"] = work["product_id"].map(lambda pid: PRODUCT_QUANTITIES.get(int(pid), 1.0))
        return work

    def retrain_and_version(
        self,
        merged_df: Optional[pd.DataFrame] = None,
        force: bool = False,
        save_artifacts: bool = True,
    ) -> Dict[str, Any]:
        """Run drift check + chronological Champion-Challenger retraining on merged history."""
        df_raw = merged_df if merged_df is not None else load_merged_history(include_scraped_history=True)
        if df_raw.empty:
            return {"status": "SKIPPED", "reason": "No historical data available"}

        df = self._prepare_training_frame(df_raw)
        drift_info = self.check_data_drift(scraped_hist_df=None)

        current_meta: Dict[str, Any] = {}
        if METADATA_PATH.exists():
            with open(METADATA_PATH, "r", encoding="utf-8") as f:
                current_meta = json.load(f)

        prev_rows = int(current_meta.get("dataset_rows", 0))
        new_rows_delta = len(df) - prev_rows

        if not force and new_rows_delta < self.min_new_rows_for_retrain and not drift_info["drift_detected"]:
            return {
                "status": "UP_TO_DATE",
                "dataset_rows": len(df),
                "prev_rows": prev_rows,
                "drift_info": drift_info,
                "promoted": False,
            }

        train_df, test_df = split_chronologically(df, test_ratio=0.33)
        metrics, best_name, best_holdout_pipe = train_and_compare_models(train_df, test_df)
        challenger_mae = metrics[best_name]["mae"]

        prev_best_name = current_meta.get("best_model")
        champion_mae = (
            current_meta.get("models_evaluated", {}).get(prev_best_name, {}).get("mae")
            if prev_best_name
            else None
        )

        # Promote challenger if first model, dataset grew, drift detected, or MAE improved
        promote = (
            champion_mae is None
            or new_rows_delta > 0
            or drift_info["drift_detected"]
            or challenger_mae <= float(champion_mae)
            or force
        )

        per_prod_df = evaluate_per_product_performance(test_df, best_holdout_pipe)
        model_factories = {
            "Linear Regression": lambda: LinearRegression(),
            "Decision Tree": lambda: DecisionTreeRegressor(max_depth=4, random_state=42),
            "Random Forest": lambda: RandomForestRegressor(n_estimators=50, max_depth=4, random_state=42),
        }
        cv_summary = run_time_series_cv(df, model_factories[best_name])

        new_metadata = {
            "trained_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "dataset_rows": len(df),
            "train_rows": len(train_df),
            "test_rows": len(test_df),
            "features": FEATURE_COLS,
            "target": TARGET_COL,
            "models_evaluated": metrics,
            "best_model": best_name,
            "time_series_cv": cv_summary,
            "overall_mean_mape_pct": round(float(per_prod_df["mape_pct"].mean()), 2) if not per_prod_df.empty else None,
            "available_periods": list(SmartCartPricePredictor.available_periods),
            "data_drift": drift_info,
            "limitations": [
                "Combines historical observations with verified scraped updates",
                "Uses deterministic snapshot feeds unless authorized external targets are configured",
            ],
        }

        if promote and save_artifacts:
            final_pipe = Pipeline([
                ("preprocessor", build_preprocessor()),
                ("regressor", model_factories[best_name]()),
            ])
            final_pipe.fit(df[FEATURE_COLS], df[TARGET_COL])
            predictor = SmartCartPricePredictor(model=final_pipe, metadata=new_metadata)
            predictor.save(MODEL_PATH)

            # Record version entry
            versions: List[Dict[str, Any]] = []
            if VERSIONS_PATH.exists():
                try:
                    with open(VERSIONS_PATH, "r", encoding="utf-8") as f:
                        versions = json.load(f)
                except Exception:
                    versions = []

            versions.append({
                "version": f"v{len(versions) + 1}",
                "trained_at": new_metadata["trained_at"],
                "dataset_rows": len(df),
                "best_model": best_name,
                "test_mae": challenger_mae,
                "test_r2": metrics[best_name]["r2_score"],
                "cv_mae_mean": cv_summary["cv_mae_mean"],
                "drift_detected": drift_info["drift_detected"],
            })
            VERSIONS_PATH.parent.mkdir(parents=True, exist_ok=True)
            with open(VERSIONS_PATH, "w", encoding="utf-8") as f:
                json.dump(versions, f, indent=2)

        return {
            "status": "RETRAINED" if promote else "REJECTED_CHALLENGER",
            "dataset_rows": len(df),
            "new_rows_delta": new_rows_delta,
            "best_model": best_name,
            "challenger_mae": challenger_mae,
            "champion_mae": champion_mae,
            "promoted": promote,
            "drift_info": drift_info,
            "cv_summary": cv_summary,
        }


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print("=" * 65)
    print("SmartCart AI: Automated Drift Check & Model Retrainer")
    print("=" * 65)
    retrainer = ModelRetrainer()
    res = retrainer.retrain_and_version(force=False, save_artifacts=True)
    print(json.dumps(res, indent=2))
