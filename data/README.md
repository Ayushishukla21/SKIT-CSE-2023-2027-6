# SmartCart AI – Data Directory Structure & Documentation

**Role:** Ayushi Shukla (`23ESKCS039`) — AI Lead, Data Engineering, ML Prediction, Smart Recommendations, NLP Chatbot & Budget Planning  
**Project:** SmartCart AI – Intelligent Grocery Price Monitoring and Recommendation Platform  
**Status:** Complete Data, ML, Recommendation, Budget Planning, Alert, Fake-Discount, Offer, & NLP Modules

---

## 1. Directory Structure

```text
data/
├── README.md                              # This documentation file
├── data/scraper_targets.json              # Declarative platform targets & compliance config
├── offers.csv                             # Seed promotional offers
├── prices.csv                             # Baseline snapshot prices across platforms
├── products.csv                           # Canonical product catalog (6 core grocery items)
├── raw/
│   ├── html_snapshots/                    # Realistic offline storefront HTML fixtures (4 platforms)
│   ├── historical_prices_raw.csv          # Raw historical observations (966 rows with dirty test cases)
│   ├── raw_prices.csv                     # Single-batch ingestion sample
│   └── scraped_listings_raw.csv           # Raw DOM-extracted storefront listings from ScraperService
└── processed/
    ├── scraped_prices_latest.csv          # Clean canonically matched scraper output (24 records)
    ├── scraped_price_history.csv          # Idempotent change-only scraped price history log
    ├── genuine_price_history.csv          # Non-demo (manual / authorized) validated history
    ├── pending_backend_updates.csv        # Clean delta feed ready for price_monitor_service
    ├── feeds/                             # Per-platform JSON feeds for backend PlatformCollector
    ├── integration_readiness_report.json  # Verified backend/frontend contract check summary
    ├── future_horizon_benchmark.json      # Strict future-target ML vs Naive baseline report
    ├── scraped_rejected_listings.csv      # Unmatched/invalid scraped cards rejected with reasons
    ├── scraper_health_report.json         # Selector coverage & price drift anomaly report
    ├── scraper_run_log.json               # Scraper run telemetry & per-platform status log
    ├── historical_prices_clean.csv        # Cleaned, normalized historical dataset (960 rows, 40 days)
    ├── ml_ready_prices.csv                # Backward-looking lag features (prev_price, price_change, calendar)
    ├── price_prediction_features.csv      # Training features for regression forecasting (917 available rows)
    ├── product_mapping.csv                # Cross-platform raw title to canonical product mapping
    ├── dataset_coverage_summary.csv       # Observation counts and coverage audit across 24 combinations
    ├── price_analysis_summary.csv         # Per-combination min, max, mean, std, and CV% volatility
    ├── price_platform_summary.csv         # Aggregated price summary by product and platform
    ├── cheapest_platform_by_product.csv   # Historical cheapest platform per product
    ├── price_changes.csv                  # Chronological row-by-row price delta log
    ├── price_volatility.csv               # Price spread and volatility metrics
    ├── platform_price_change_summary.csv  # Average price movement by platform
    ├── product_price_change_summary.csv   # Average/max price movement by product
    ├── top_price_volatility.csv           # Most volatile product-platform pairs
    ├── historical_rejected_records.csv    # Audit log of rejected/invalid raw records with reasons
    ├── ml_model_evaluation_report.csv     # Per-product holdout MAE, RMSE, and MAPE% metrics
    ├── discount_verifications.csv         # Fake discount and deceptive price hike audit log
    ├── offer_analysis.csv                 # Offer impact analysis per API_CONTRACT.md 2.2 semantics
    ├── smart_recommendations.csv          # Buy-Now / Buy-As-Needed cross-platform recommendations
    ├── personalized_alternatives.csv      # Healthy and budget-conscious product substitutes
    ├── optimized_baskets.csv              # Delivery-fee & threshold-aware household basket scenarios
    ├── active_alerts.csv                  # Active price-drop, platform-deal, and budget alerts
    ├── chatbot_sample_responses.json      # Verified multi-intent NLP chatbot sample transcripts
    ├── shopping_insights_summary.json     # Unified pipeline insights JSON summary
    ├── clean_prices.csv                   # Validated batch price records
    ├── processed_offers.csv               # Preprocessed active offers
    ├── processed_prices.csv               # Preprocessed snapshot prices
    └── processed_products.csv             # Preprocessed canonical products with normalized fields
```

---

## 2. Key Dataset Files

### `data/processed/historical_prices_clean.csv`
- **Purpose:** Primary historical price dataset for price trend monitoring, cross-platform comparison, and ML feature extraction (DEMO / HISTORICAL DEMO DATA).
- **Row count:** 960 rows across 40 consecutive days (`2026-09-01T10:00:00Z` to `2026-10-10T10:00:00Z`).
- **Products:** 6 canonical grocery items across 4 platforms (Blinkit, Zepto, Instamart, Flipkart Minutes).
- **Format:** UTF-8 CSV, strict ISO 8601 UTC timestamps, sorted by `(product_id, platform_id, recorded_at)`.
- **Unavailable Rule:** Unavailable products (`available = False`) strictly have blank/NaN prices (never `0`).

### `data/processed/ml_ready_prices.csv` & `price_prediction_features.csv`
- **Purpose:** Leak-free historical time-series feature tables (`prev_price`, `prev_recorded_at`, `price_change`, `price_change_pct`, rolling 3-day stats, calendar features, and `target_price`).
- **Data Leakage Guarantee:** Strictly backward-looking within `(product_id, platform_id)` groups; no future data leakage.

---

## 3. How to Run the Pipeline & Tests

### Execute All 12 End-to-End Pipeline Stages
```bash
python data_pipeline/run_pipeline.py
```

### Validate Datasets & Check ML Readiness
```bash
python validate_dataset.py
python data_pipeline/check_ml_readiness.py
```

### Run Automated Test Suite
```bash
pytest tests/ -v
```
