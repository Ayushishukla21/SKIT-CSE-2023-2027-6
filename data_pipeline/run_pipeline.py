"""End-to-End Data Pipeline Master Orchestrator for SmartCart AI.

Role: Ayushi Shukla (23ESKCS039) - AI Lead, ML Prediction, Smart Recommendations & Budget Planning
Sprint 1-5 Complete Autonomous Pipeline

Executes all data engineering, ML modeling, and decision analytics in sequence:
1. Data Preparation & Cleaning (prepare_historical_data.py)
2. Dataset Coverage Audit (coverage_audit.py)
3. ML Feature Engineering (feature_engineering.py)
4. Historical Price Analysis & Volatility (price_analysis.py)
5. ML Price Prediction Training & Evaluation (price_prediction_model.py)
6. Fake Discount & Promotional Verification (fake_discount_detector.py)
7. Smart Recommendations Engine (recommendation_engine.py)
8. Personalized Healthy Alternatives (personalized_recommendations.py)
9. Budget Planning & Basket Optimization (budget_planner.py, basket_optimizer.py)
10. Deal and Price Drop Alerts (alert_engine.py)
"""

from __future__ import annotations

import logging
from pathlib import Path
import sys
import time
from typing import Any, Dict, List

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from data_pipeline.prepare_historical_data import main as run_data_prep
from data_pipeline.coverage_audit import audit_coverage
from data_pipeline.feature_engineering import generate_ml_features
from data_pipeline.price_analysis import analyze_historical_prices
from data_pipeline.price_prediction_model import train_and_compare_models, train_and_save_pipeline
from data_pipeline.fake_discount_detector import audit_discounts
from data_pipeline.recommendation_engine import generate_recommendations
from data_pipeline.personalized_recommendations import generate_alternatives_report
from data_pipeline.basket_optimizer import AdvancedBasketOptimizer
from data_pipeline.alert_engine import SmartAlertEngine

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("SmartCartPipeline")


def run_full_pipeline() -> Dict[str, Any]:
    """Execute the full SmartCart AI data and AI/ML pipeline."""
    start_time = time.time()
    summary: Dict[str, Any] = {}

    print("=" * 75)
    print("SMARTCART AI: EXECUTING END-TO-END DATA & ML PIPELINE (Ayushi Shukla)")
    print("=" * 75)

    # Step 1: Historical Data Preparation
    print("\n[Step 1/10] Preparing and normalizing historical price dataset...")
    run_data_prep()
    summary["step_1_data_prep"] = "COMPLETED"

    # Step 2: Coverage Audit
    print("\n[Step 2/10] Auditing dataset coverage across products & platforms...")
    cov_df, cov_metrics = audit_coverage()
    summary["step_2_coverage"] = {
        "total_records": cov_metrics["total_records"],
        "combinations": cov_metrics["total_combinations"],
        "availability_rate_pct": cov_metrics["overall_available_rate_pct"],
    }
    print(f"      Coverage: {cov_metrics['total_records']} records, {cov_metrics['overall_available_rate_pct']}% availability.")

    # Step 3: Feature Engineering
    print("\n[Step 3/10] Engineering lag, trend, and calendar features...")
    ml_df = generate_ml_features()
    summary["step_3_features"] = {"shape": ml_df.shape}
    print(f"      Engineered {ml_df.shape[1]} features across {len(ml_df)} rows.")

    # Step 4: Price & Volatility Analysis
    print("\n[Step 4/10] Computing price volatility, spread, and platform rankings...")
    analysis_df, analysis_overview = analyze_historical_prices()
    summary["step_4_analysis"] = {"records": len(analysis_df)}
    print(f"      Analysis generated {len(analysis_df)} platform-product metrics.")

    # Step 5: ML Price Prediction Training
    print("\n[Step 5/10] Training and evaluating regression models...")
    saved_predictor, metadata = train_and_save_pipeline()
    best_algo = metadata.get("best_model", metadata.get("best_algorithm", "Unknown"))
    best_metrics = metadata.get("models_evaluated", {}).get(best_algo, {})
    summary["step_5_ml_model"] = {
        "best_algorithm": best_algo,
        "test_mae": best_metrics.get("mae"),
        "test_r2": best_metrics.get("r2_score"),
    }
    print(f"      Best ML Model: {best_algo} (MAE: INR {best_metrics.get('mae')}, R2: {best_metrics.get('r2_score')}).")

    # Step 6: Fake Discount Detection
    print("\n[Step 6/10] Auditing promotions for deceptive markups and fake discounts...")
    discount_df = audit_discounts()
    fake_count = int(discount_df["is_fake"].sum()) if "is_fake" in discount_df.columns else 0
    summary["step_6_fake_discounts"] = {"total_audited": len(discount_df), "fake_discounts_flagged": fake_count}
    print(f"      Audited {len(discount_df)} promotional prices; flagged {fake_count} deceptive discounts.")

    # Step 7: Smart Recommendations
    print("\n[Step 7/10] Generating cross-platform grocery recommendations...")
    recs_df = generate_recommendations()
    summary["step_7_recommendations"] = {"products_recommended": len(recs_df)}
    print(f"      Generated recommendations for {len(recs_df)} products.")

    # Step 8: Personalized Alternatives
    print("\n[Step 8/10] Mapping personalized healthy and value alternatives...")
    alts_df = generate_alternatives_report()
    summary["step_8_alternatives"] = {"alternatives_mapped": len(alts_df)}
    print(f"      Mapped {len(alts_df)} healthy and cost-saving product alternatives.")

    # Step 9: Basket Optimization
    print("\n[Step 9/10] Optimizing household baskets and platform delivery thresholds...")
    opt = AdvancedBasketOptimizer()
    scenarios_df = opt.export_sample_scenarios()
    summary["step_9_baskets"] = {"scenarios_evaluated": len(scenarios_df)}
    print(f"      Evaluated {len(scenarios_df)} household shopping scenarios.")

    # Step 10: Alert Generation
    print("\n[Step 10/10] Scanning for active deals, price drops, and budget limits...")
    alert_engine = SmartAlertEngine()
    active_alerts = alert_engine.generate_active_alerts()
    summary["step_10_alerts"] = {"active_alerts_count": len(active_alerts)}
    print(f"      Generated {len(active_alerts)} active consumer alerts.")

    elapsed = round(time.time() - start_time, 2)
    summary["total_pipeline_time_sec"] = elapsed
    print("\n" + "=" * 75)
    print(f"ALL PIPELINE MODULES EXECUTED SUCCESSFULLY IN {elapsed}s!")
    print("=" * 75)

    return summary


if __name__ == "__main__":
    run_full_pipeline()
