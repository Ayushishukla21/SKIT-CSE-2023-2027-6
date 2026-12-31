# SKIT-CSE-2023-2027-6 — SmartCart AI (Data, ML, Recommendations, Budget & NLP Pipeline)

## Overview
This directory contains the Data Engineering, Machine Learning Price Prediction, Smart Recommendation Engine, Personalized Alternatives, Fake Discount Detector, Offer Evaluator, Smart Budget Planner, Basket Delivery Optimizer, Deal & Budget Alert Engine, and NLP Shopping Chatbot developed for **SmartCart AI**.

## Setup
Install the Python dependencies required for the data and AI/ML pipeline:

```bash
pip install -r requirements.txt
```

## Run Complete End-to-End Pipeline (12 Stages)
Run the master pipeline orchestrator from the project root:

```bash
python data_pipeline/run_pipeline.py
```

### Individual Modules
- **Web Scraper & Storefront Extractor:** `python data_pipeline/scraper/live_runner.py --mode auto`
- **Scheduled Scrape Refresh, Ingestion & Health Check:** `python data_pipeline/scraper/scheduled_refresh.py`
- **Automated Drift Check & ML Retraining:** `python data_pipeline/model_retrainer.py`
- **Genuine Non-Demo Price Ingestion:** `python data_pipeline/manual_or_live_ingest.py --csv data/raw/real_observations_template.csv --source manual --pincode 302017`
- **Strict Future-Horizon Benchmark:** `python data_pipeline/genuine_ml_pipeline.py`
- **Backend/Frontend Integration Contract Check:** `python data_pipeline/integration_contract_check.py`
- **Batch Price Processing:** `python data_pipeline/price_processing.py`
- **Historical Data Preparation:** `python data_pipeline/prepare_historical_data.py`
- **ML Price Prediction Model:** `python data_pipeline/price_prediction_model.py` (outputs `models/price_prediction_model.pkl` & `data/processed/ml_model_evaluation_report.csv`)
- **Fake Discount Detector:** `python data_pipeline/fake_discount_detector.py`
- **Offer & Coupon Evaluator:** `python data_pipeline/offer_evaluator.py`
- **Smart Recommendation Engine:** `python data_pipeline/recommendation_engine.py`
- **Personalized Healthy & Budget Substitutes:** `python data_pipeline/personalized_recommendations.py`
- **Smart Budget Planner & Fee Optimizer:** `python data_pipeline/budget_planner.py` & `python data_pipeline/basket_optimizer.py`
- **Deal & Budget Alert Engine:** `python data_pipeline/alert_engine.py`
- **NLP Shopping Assistant Chatbot:** `python data_pipeline/chatbot_engine.py`

## Validation & Automated Tests
```bash
python validate_dataset.py
python data_pipeline/check_ml_readiness.py
pytest tests/ -v
```
