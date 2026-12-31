"""End-to-End Data Pipeline Master Orchestrator for SmartCart AI.

Role: Ayushi Shukla (23ESKCS039) - AI Lead, ML Prediction, Smart Recommendations, Chatbot & Budget Planning
Sprint 1-6 Complete Autonomous AI & Data Pipeline

Executes all data engineering, ML modeling, NLP chatbot, and decision analytics in sequence:
1. Data Preparation & Cleaning (prepare_historical_data.py)
2. Dataset Coverage Audit (coverage_audit.py)
3. ML Feature Engineering (feature_engineering.py & price_feature_engineering.py)
4. Historical Price Analysis & Volatility (price_analysis.py)
5. ML Price Prediction Training & Evaluation (price_prediction_model.py)
6. Fake Discount & Promotional Verification (fake_discount_detector.py)
7. Offer & Coupon Impact Evaluation (offer_evaluator.py)
8. Smart Recommendations Engine (recommendation_engine.py)
9. Personalized Healthy Alternatives (personalized_recommendations.py)
10. Budget Planning & Basket Optimization (budget_planner.py, basket_optimizer.py)
11. Deal and Price Drop Alerts (alert_engine.py)
12. NLP Chatbot Smoke Execution & Unified Insights Export (chatbot_engine.py)
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
from pathlib import Path
import sys
import time
from typing import Any, Dict

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from data_pipeline.prepare_historical_data import main as run_data_prep
from data_pipeline.coverage_audit import audit_coverage
from data_pipeline.feature_engineering import generate_ml_features
from data_pipeline.price_feature_engineering import prepare_features as prepare_price_features
from data_pipeline.price_analysis import analyze_historical_prices
from data_pipeline.price_prediction_model import train_and_save_pipeline
from data_pipeline.fake_discount_detector import audit_discounts
from data_pipeline.offer_evaluator import analyze_offers
from data_pipeline.recommendation_engine import generate_recommendations
from data_pipeline.personalized_recommendations import generate_alternatives_report
from data_pipeline.basket_optimizer import AdvancedBasketOptimizer
from data_pipeline.alert_engine import SmartAlertEngine
from data_pipeline.chatbot_engine import SmartCartChatbot
from data_pipeline.genuine_ml_pipeline import evaluate_future_horizon_models
from data_pipeline.integration_contract_check import run_integration_contract_check
from data_pipeline.model_retrainer import ModelRetrainer
from data_pipeline.scraper import LiveScraperRunner
from validate_dataset import validate_historical_dataset

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("SmartCartPipeline")

INSIGHTS_SUMMARY_JSON = BASE_DIR / "data" / "processed" / "shopping_insights_summary.json"


def run_full_pipeline(export_summary: bool = True) -> Dict[str, Any]:
    """Execute the full SmartCart AI data, ML, NLP, and decision analytics pipeline."""
    start_time = time.time()
    summary: Dict[str, Any] = {
        "generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "owner": "Ayushi Shukla (23ESKCS039)",
        "data_source": "DEMO / HISTORICAL DEMO DATA",
    }

    print("=" * 75)
    print("SMARTCART AI: EXECUTING END-TO-END DATA, SCRAPER, ML & NLP PIPELINE (Ayushi Shukla)")
    print("=" * 75)

    # Step 0: Configurable Storefront Scraping, Ingestion Bridge & Health Check
    print("\n[Step 0/12] Running configurable scraper targets, ingestion bridge & health monitor...")
    runner_res = LiveScraperRunner().run(mode="auto", export_files=True)
    scrape_summary = runner_res["summary"]
    health_report = runner_res["health"]
    summary["step_0_web_scraping"] = {
        "mode": scrape_summary["requested_mode"],
        "cards_parsed": scrape_summary["total_cards_parsed"],
        "clean_matched_records": scrape_summary["clean_matched_records"],
        "rejected_records": scrape_summary["rejected_records"],
        "match_rate_pct": scrape_summary["match_rate_pct"],
        "ingestion_counts": runner_res["ingestion"]["counts"],
        "health_status": health_report["status"],
        "coverage_pct": health_report["coverage_pct"],
    }
    print(
        f"      Scraped {scrape_summary['total_cards_parsed']} cards -> "
        f"{scrape_summary['clean_matched_records']} matches | "
        f"Health: {health_report['status']} ({health_report['coverage_pct']}% coverage)."
    )

    # Step 1: Historical Data Preparation
    print("\n[Step 1/12] Preparing and normalizing historical price dataset...")
    run_data_prep()
    summary["step_1_data_prep"] = "COMPLETED"

    # Step 2: Coverage Audit
    print("\n[Step 2/12] Auditing dataset coverage across products & platforms...")
    _, cov_metrics = audit_coverage()
    summary["step_2_coverage"] = {
        "total_records": cov_metrics["total_records"],
        "combinations": cov_metrics["total_combinations"],
        "availability_rate_pct": cov_metrics["overall_available_rate_pct"],
    }
    print(f"      Coverage: {cov_metrics['total_records']} records, {cov_metrics['overall_available_rate_pct']}% availability.")

    # Step 3: Feature Engineering (both ml_ready_prices.csv and price_prediction_features.csv)
    print("\n[Step 3/12] Engineering lag, rolling, trend, and calendar features...")
    ml_df = generate_ml_features()
    prepare_price_features()
    summary["step_3_features"] = {"ml_ready_shape": list(ml_df.shape)}
    print(f"      Engineered {ml_df.shape[1]} features across {len(ml_df)} rows.")

    # Step 4: Price & Volatility Analysis
    print("\n[Step 4/12] Computing price volatility, spread, and platform rankings...")
    analysis_df, _ = analyze_historical_prices()
    summary["step_4_analysis"] = {"records": len(analysis_df)}
    print(f"      Analysis generated {len(analysis_df)} platform-product metrics.")

    # Step 5: ML Price Prediction Training + Automated Drift / Versioning Check
    print("\n[Step 5/12] Training & evaluating regression models on full feature dataset + drift check...")
    _, metadata = train_and_save_pipeline()
    retrainer = ModelRetrainer()
    retrain_res = retrainer.retrain_and_version(force=False, save_artifacts=True)
    best_algo = metadata.get("best_model", "Unknown")
    best_metrics = metadata.get("models_evaluated", {}).get(best_algo, {})
    summary["step_5_ml_model"] = {
        "dataset_rows": retrain_res.get("dataset_rows", metadata.get("dataset_rows")),
        "train_rows": metadata.get("train_rows"),
        "test_rows": metadata.get("test_rows"),
        "best_algorithm": retrain_res.get("best_model", best_algo),
        "test_mae": best_metrics.get("mae"),
        "test_rmse": best_metrics.get("rmse"),
        "test_r2": best_metrics.get("r2_score"),
        "overall_mean_mape_pct": metadata.get("overall_mean_mape_pct"),
        "time_series_cv": metadata.get("time_series_cv"),
        "retrain_status": retrain_res.get("status"),
        "drift_detected": retrain_res.get("drift_info", {}).get("drift_detected", False),
    }
    print(
        f"      Best ML Model: {best_algo} on {metadata.get('dataset_rows')} rows "
        f"(MAE: INR {best_metrics.get('mae')}, R2: {best_metrics.get('r2_score')})."
    )

    # Step 6: Fake Discount Detection
    print("\n[Step 6/12] Auditing promotions for deceptive markups and fake discounts...")
    discount_df = audit_discounts()
    fake_count = int(discount_df["is_fake"].sum()) if "is_fake" in discount_df.columns else 0
    summary["step_6_fake_discounts"] = {"total_audited": len(discount_df), "fake_discounts_flagged": fake_count}
    print(f"      Audited {len(discount_df)} promotional prices; flagged {fake_count} deceptive discounts.")

    # Step 7: Offer & Coupon Impact Evaluation
    print("\n[Step 7/12] Evaluating platform offers and cart coupons...")
    offers_df = analyze_offers()
    summary["step_7_offers"] = {"active_offers_analyzed": len(offers_df)}
    print(f"      Analyzed {len(offers_df)} active platform offers.")

    # Step 8: Smart Recommendations
    print("\n[Step 8/12] Generating cross-platform grocery recommendations...")
    recs_df = generate_recommendations()
    summary["step_8_recommendations"] = {"products_recommended": len(recs_df)}
    print(f"      Generated recommendations for {len(recs_df)} products.")

    # Step 9: Personalized Alternatives
    print("\n[Step 9/12] Mapping personalized healthy and value alternatives...")
    alts_df = generate_alternatives_report()
    summary["step_9_alternatives"] = {"alternatives_mapped": len(alts_df)}
    print(f"      Mapped {len(alts_df)} healthy and cost-saving product alternatives.")

    # Step 10: Basket Optimization
    print("\n[Step 10/12] Optimizing household baskets and platform delivery thresholds...")
    opt = AdvancedBasketOptimizer()
    scenarios_df = opt.export_sample_scenarios()
    summary["step_10_baskets"] = {"scenarios_evaluated": len(scenarios_df)}
    print(f"      Evaluated {len(scenarios_df)} household shopping scenarios.")

    # Step 11: Alert Generation
    print("\n[Step 11/12] Scanning for active deals, price drops, and budget limits...")
    alert_engine = SmartAlertEngine()
    active_alerts = alert_engine.generate_active_alerts()
    summary["step_11_alerts"] = {"active_alerts_count": len(active_alerts)}
    print(f"      Generated {len(active_alerts)} active consumer alerts.")

    # Step 12: NLP Chatbot Sample Verification
    print("\n[Step 12/12] Verifying NLP Shopping Assistant intents & exporting sample QA...")
    bot = SmartCartChatbot()
    qa_results = bot.export_sample_qa()
    summary["step_12_chatbot"] = {"sample_queries_verified": len(qa_results)}
    print(f"      Verified {len(qa_results)} multi-intent chatbot responses.")

    clean_csv = BASE_DIR / "data" / "processed" / "historical_prices_clean.csv"
    val_passed, _, val_issues = validate_historical_dataset(clean_csv)
    summary["dataset_validation_passed"] = bool(val_passed)
    if not val_passed:
        logger.warning(f"Dataset validation reported issues: {val_issues}")

    future_eval = evaluate_future_horizon_models(genuine_only=False)
    summary["future_horizon_benchmark"] = {
        "status": future_eval.get("status"),
        "best_future_model": future_eval.get("best_future_model"),
        "supervised_pairs": future_eval.get("supervised_pairs"),
        "naive_baseline_mae": future_eval.get("naive_persistence_baseline", {}).get("mae"),
    }

    contract_report = run_integration_contract_check()
    summary["integration_contract_status"] = contract_report["overall_status"]

    elapsed = round(time.time() - start_time, 2)
    summary["total_pipeline_time_sec"] = elapsed

    if export_summary:
        INSIGHTS_SUMMARY_JSON.parent.mkdir(parents=True, exist_ok=True)
        with open(INSIGHTS_SUMMARY_JSON, "w", encoding="utf-8") as f:
            json.dump(summary, f, indent=2)
        logger.info(f"Exported unified insights summary to {INSIGHTS_SUMMARY_JSON}")

    print("\n" + "=" * 75)
    print(f"ALL 12 PIPELINE MODULES EXECUTED SUCCESSFULLY IN {elapsed}s!")
    print("=" * 75)

    return summary


if __name__ == "__main__":
    run_full_pipeline()
