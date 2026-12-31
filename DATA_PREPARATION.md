# SmartCart AI – Data Preparation

## 1. Data Source

The dataset is based on the existing SmartCart AI demo data.

The historical price dataset is DEMO / HISTORICAL DEMO DATA.
It is not live scraped marketplace data.

## 2. Dataset Fields

The dataset contains:

- product_id
- product_name
- brand
^))O- category
- platform_id
- platform
- price
- currency
- available
- recorded_at
- quantity
- unit

## 3. Data Cleaning

The cleaning pipeline handles:

- Missing product IDs
- Missing platform IDs
- Invalid prices
- Negative prices
- Duplicate observations
- Unavailable products
- Inconsistent product names
- Inconsistent platform names
- Timestamp normalization
- Dataset sorting

## 4. Missing Values

Unavailable products should have a NULL/NaN price.^X

Unavailable products are not treated as having a price of zero.

## 5. Duplicate Handling

Duplicate observations are checked using:

product_id + platform_id + recorded_at

## 6. Product Normalization

Product names are normalized using a reusable Python function.

This helps identify the same product across different platforms even
when the product name has small formatting differences.

## 7. Platform Normalization

The dataset uses consistent platform IDs:

- 1 = Blinkit
- 2 = Zepto
- 3 = Instamart
- 4 = Flipkart Minutes

## 8. Timestamp Normalization

Timestamps are stored in a consistent ISO-style UTC format.

## 9. ML Readiness

The cleaned dataset provides structured historical price observations
across multiple products, platforms and dates.

It can be used for:

- Historical price analysis
- Product/platform comparison
- Price trend analysis
- Future ML price prediction

## 10. Validation

The final dataset was validated for:

- Required columns
- Missing identifiers
- Invalid prices
- Negative prices
- Duplicate observations
- Unavailable products with prices
- Platform IDs
- Timestamp format
- Dataset sorting

Validation result:

PASS

## 11. Dataset Summary

Rows: 36

Products: 6

Platforms: 4

Date range:
2026-09-01T10:00:00Z to 2026-09-05T10:25:00Z

Missing values: 0

Duplicate rows: 0

Invalid prices: 0

## 12. Limitations

This is demo/historical data and is not live scraped marketplace data.

More historical observations would be required for a production-level
ML price prediction model.

## 13. Price Trend Analysis

The processed historical dataset was further analyzed to identify price
changes, platform-level price movement, and price volatility.

The analysis generates:

- price_platform_summary.csv
- cheapest_platform_by_product.csv
- price_changes.csv
- price_volatility.csv
- platform_price_change_summary.csv
- product_price_change_summary.csv
- top_price_volatility.csv

These outputs support historical price comparison and provide useful
features and observations for the future ML price prediction stage.

The current dataset is demo/historical data and is not live scraped data.

## 14. Price Prediction Model Development (Sprint 4)

### Purpose
Develop a regression-based machine learning model to forecast future grocery product prices across quick-commerce platforms for 7-day and 30-day forecast horizons, supporting consumer decision-making.

### Feature Selection & Data Leakage Prevention
- **Input Features ($X$):**
  - Categorical: `product_id` (1..6), `platform_id` (1..4) encoded via Scikit-learn `OneHotEncoder(handle_unknown="ignore")`.
  - Numerical: `quantity` (pack size), `day_of_week` (0=Monday..6=Sunday), `month` (1..12).
- **Target Variable ($y$):** `target_price` (actual retail selling price in INR).
- **Leakage Prevention:**
  - `target_price` and current `price` are strictly excluded from input feature matrix $X$.
  - Missing prices and unavailable products are never replaced with arbitrary zero values.

### Chronological Train / Test Split
To reflect real-world time-series forecasting and prevent future-to-past data leakage:
- **Training Set:** Earlier observations from `2026-09-01` (24 rows across all 6 products and 4 platforms).
- **Testing Set:** Later holdout observations from `2026-09-05` (12 rows).
- Maximum train timestamp (`2026-09-01T10:25:00Z`) is strictly prior to minimum test timestamp (`2026-09-05T10:00:00Z`).

### Algorithm Evaluation & Comparison
Three Scikit-learn regression models were evaluated on the holdout test split:

| Algorithm | MAE (INR) | MSE | RMSE (INR) | R² Score |
|---|---|---|---|---|
| **Linear Regression** | 3.08 | 11.13 | 3.34 | 0.9987 |
| **Decision Tree Regressor** (max_depth=4) | **2.99** | 14.19 | 3.77 | 0.9983 |
| **Random Forest Regressor** (n_estimators=50) | 3.38 | 23.28 | 4.83 | 0.9972 |

- **Best Model Selected:** **Decision Tree Regressor** (lowest Mean Absolute Error of ₹2.99).
- After holdout evaluation, the production pipeline fits the selected architecture on all available verified records.

### Model Serialization
- The trained pipeline (preprocessing + regressor) is serialized to:
  `models/price_prediction_model.pkl` using `joblib`.
- Evaluation scores, metadata, features, and training date are stored in:
  `models/model_metadata.json`.

### Prediction Interface & Backend Integration
- Implemented `SmartCartPricePredictor` in `data_pipeline/price_prediction_model.py`.
- Adheres directly to the integration contract defined in `smartcart-backend/backend/app/services/prediction_service.py`:
  - `available_periods = (7, 30)`
  - `predict(product_id, platform_id, history, days)`
  - Outputs structured predictions: `[{"date": "YYYY-MM-DD", "days_ahead": k, "predicted_price": float}]`.
  - Implements smooth trend-blending with bounded drift ($\pm 0.5\%$ daily max) anchored to the latest observed actual price.
  - Safe error handling: raises `ValueError` for invalid IDs or $< 2$ history points, safely returning `PREDICTION_UNAVAILABLE` (404) without fabricating prices.

### How to Run & Retrain
Run from project root:
```bash
python data_pipeline/price_prediction_model.py
```
Run automated test suite:
```bash
pytest tests/test_price_prediction_model.py -v
```

### Limitations
- The model is trained on simulated historical demo data (36 observations).
- The high $R^2$ scores reflect the structured nature of the demo catalog.
- Production deployment will require retraining on multi-month live feeds with weather, demand, and festival variables.

## 15. Smart Recommendation Engine (Sprint 5 - Module 4)

### Purpose
Implements multi-platform recommendation algorithms (`data_pipeline/recommendation_engine.py`) that compare canonical grocery prices across Blinkit, Zepto, Instamart, and Flipkart Minutes, calculating concrete savings in INR and percentage, and providing "Buy Now vs Wait" decision guidance.

### Capabilities & Algorithm Design
1. **Cheapest Platform Identification (`get_cheapest_platform`):**
   - Resolves lowest retail price for any canonical product across active quick-commerce platforms.
   - Evaluates availability (`available=True` and non-null price).
   - Computes maximum cross-platform savings $\Delta P = P_{\text{highest}} - P_{\text{cheapest}}$ and percentage savings $\frac{\Delta P}{P_{\text{highest}}} \times 100\%$.
2. **Top Deal Discovery (`get_best_deal_products`):**
   - Ranks products dynamically by relative cross-platform price spread.
   - Classifies deals into ratings (`EXCELLENT` $\ge 7\%$, `GOOD` $\ge 3\%$, `MODERATE`).
3. **Favorable Trend Detection (`get_favorable_trend_products`):**
   - Identifies products currently trading below their historical baseline ($P_{\text{current}} < \mu_{\text{historical}}$).
4. **End-to-End Shopping Recommendation (`get_product_recommendation`):**
   - Combines price spread, recent volatility, and trend to generate consumer advice (`BUY_NOW`, `BUY_AS_NEEDED`, or `WAIT_IF_POSSIBLE`).
5. **Report Export:**
   - Automatically exports all product recommendations to `data/processed/smart_recommendations.csv`.

---

## 16. Smart Budget Planner (Sprint 5 - Module 5)

### Purpose
Provides grocery basket optimization and monthly allowance tracking (`data_pipeline/budget_planner.py`), helping users stay within financial limits by identifying optimal platforms and suggesting actionable substitutions.

### Capabilities & Algorithm Design
1. **Multi-Store Basket Costing (`evaluate_basket_on_platform`):**
   - Calculates total expenditure for arbitrary basket items $[(p_i, q_i)]$ across each platform.
   - Safely detects platform fulfillment gaps (e.g., Tata Tea out of stock on Flipkart Minutes).
2. **Single-Store vs Split-Cart Optimization:**
   - **Optimal Platform:** Identifies the single merchant that can fulfill the entire basket for the lowest total cost.
   - **Split-Store Basket:** Calculates the theoretical lowest spend by procuring each individual item from its cheapest merchant, quantifying extra multi-store savings.
3. **Budget Compliance & Status Tracking:**
   - `budget_utilization_pct` = $\frac{\text{Basket Cost}}{\text{Monthly Budget}} \times 100\%$
   - Status classifications:
     - `WITHIN_BUDGET` ($\le 90\%$)
     - `NEAR_LIMIT` ($90\% - 100\%$)
     - `OVER_BUDGET` ($> 100\%$)
4. **Budget Recovery Recommendations:**
   - Recommends switching from high-cost platforms to optimal platforms.
   - Recommends quantity reductions for the highest expenditure line items to eliminate budget deficits.
5. **Secure Input Validation:**
   - Rejects empty shopping baskets, negative budgets, non-integer or zero quantities, and invalid product IDs with informative `ValueError` exceptions.

---

## 17. Deal & Price Drop Alert Logic (Sprint 5 - Module 6)

### Purpose
Monitors price fluctuations, competitor spreads, and budget thresholds (`data_pipeline/alert_engine.py`) to generate decoupled alert payloads ready for downstream notification channels (SMS, email, push notifications).

### Capabilities & Alert Types
1. **Price Drop Alerts (`ALERT_TYPE_PRICE_DROP`):**
   - Detects when a product's price drops significantly compared to previous observations ($\ge 2\%$ or $\ge ₹1$).
   - Severity tagged as `HIGH` ($\ge 5\%$) or `MEDIUM`.
2. **Platform Deal Alerts (`ALERT_TYPE_PLATFORM_DEAL`):**
   - Triggers when cross-platform price disparity exceeds threshold ($\ge 4\%$).
   - Flags the best platform, competitor price, and exact savings.
3. **Budget Consumption Alerts (`ALERT_TYPE_BUDGET_THRESHOLD`):**
   - `WARNING`: Triggered when current monthly spending reaches $85\% - 100\%$ of limit.
   - `CRITICAL`: Triggered when spending exceeds monthly budget, calculating exact deficit.
4. **Decoupled Architecture & Reporting:**
   - Detection logic is cleanly separated from delivery mechanisms.
   - Saves active deals and price drops to `data/processed/active_alerts.csv`.

---

## 18. Fake Discount & Artificial Price Hike Detection (SRS Process 4.0)

### Purpose
Implements algorithmic auditing (`data_pipeline/fake_discount_detector.py`) to detect deceptive marketing in quick-commerce apps, where vendors artificially inflate reference MRPs or raise base prices prior to promotional events.

### Capabilities & Classification Rules
1. **Promotional Authenticity Verification:**
   - Compares promotional retail price against:
     - Declared reference MRP (claimed discount %).
     - 30-day historical moving average ($\mu_{\text{historical}}$).
     - 30-day historical price band ($P_{\min}, P_{\max}$).
2. **Classification Categories:**
   - `GENUINE_DEAL`: Retail price is genuinely $\ge 3\%$ below 30-day historical mean ($P < \mu_{30} \times 0.97$). Risk Score $\le 20\%$.
   - `NORMAL_PRICE`: Retail price falls within expected historical variance ($\pm 3\%$). Risk Score $\approx 30\%$.
   - `FAKE_DISCOUNT`: Claimed discount exists against inflated MRP, but retail price is at or above historical average ($P \ge \mu_{30}$). Risk Score $\approx 80\%$.
   - `PRICE_HIKE_DISGUISED_AS_SALE`: Retail price is actually $\ge 5\%$ higher than historical average ($P > \mu_{30} \times 1.05$), despite sale banners. Risk Score $\ge 90\%$.
3. **Audit Export:**
   - Exports verification logs to `data/processed/discount_verifications.csv`.

---

## 19. Personalized & Healthier Grocery Recommendations (SRS Chapter 2 & 5)

### Purpose
Implements tailored grocery substitutions (`data_pipeline/personalized_recommendations.py`) inspired by literature review research papers (*A Machine Learning Algorithm for Personalized Healthy Grocery Product Recommendations, 2025*).

### Capabilities & User Preference Profiles
1. **User Profiling Modes:**
   - `BUDGET_CONSCIOUS`: Recommends equal-utility brand alternatives with lower cost per unit (e.g. Fortune Chakki Fresh Atta vs Aashirvaad, Mother Dairy vs Amul).
   - `HEALTH_FIRST`: Recommends nutritionally superior alternatives (e.g. low-sodium salt, whole wheat/multigrain flours, nutrient-dense breakfast options).
   - `BALANCED`: Presents both nutritional upgrades and value alternatives with estimated price impacts.
2. **Catalog Metadata:**
   - Enhanced product catalog with health scores ($1 - 10$), nutritional tags, and relative price multipliers.
3. **Alternatives Export:**
   - Automatically exports alternative mappings to `data/processed/personalized_alternatives.csv`.

---

## 20. Advanced Basket Optimizer with Delivery Fee & Threshold Analysis

### Purpose
Extends budget planning (`data_pipeline/basket_optimizer.py`) by modeling the real-world economics of quick-commerce grocery orders, incorporating platform delivery fees, free-delivery thresholds, and threshold filler opportunities.

### Capabilities & Decision Logic
1. **True Net Cost Modeling:**
   - $\text{Net Total Cost} = \text{Basket Subtotal} + \text{Platform Delivery Fee}$
   - Applies live fee structures:
     - **Blinkit:** Base delivery ₹18, free delivery at ₹199.
     - **Zepto:** Base delivery ₹15, free delivery at ₹199.
     - **Instamart:** Base delivery ₹20, free delivery at ₹249.
     - **Flipkart Minutes:** Base delivery ₹15, free delivery at ₹199.
2. **Split-Cart Feasibility Check:**
   - Splitting orders across multiple stores incurs multiple delivery fees. A multi-store split cart is only recommended if net item savings exceed additional delivery charges ($\Delta \text{Savings} > \sum \text{Fees} + ₹10$).
3. **Threshold Filler Optimization:**
   - When a cart subtotal is near the free delivery threshold (e.g., ₹185 on Blinkit, gap ₹14 vs ₹18 delivery fee), the engine recommends adding an essential household item (e.g., Maggi ₹14 or Salt ₹28) so the user gains a physical product instead of paying delivery charges.
4. **Scenario Export:**
   - Saves evaluated household shopping scenarios to `data/processed/optimized_baskets.csv`.

---

## 21. Master End-to-End Orchestration Pipeline (`data_pipeline/run_pipeline.py`)

### Execution
Run the entire autonomous data engineering, ML modeling, NLP chatbot, and decision analytics suite in a single command:
```bash
python data_pipeline/run_pipeline.py
```
This script executes 12 sequential stages:
1. Data preparation & cleaning (`prepare_historical_data.py`)
2. Dataset coverage audit (`coverage_audit.py`)
3. Time-series feature engineering (`feature_engineering.py` & `price_feature_engineering.py`)
4. Historical price & volatility analysis (`price_analysis.py`)
5. ML price prediction model training on full 917-row dataset (`price_prediction_model.py`)
6. Promotional & fake discount verification (`fake_discount_detector.py`)
7. Platform offer & cart coupon evaluation (`offer_evaluator.py`)
8. Smart cross-platform recommendations (`recommendation_engine.py`)
9. Personalized healthy & budget alternatives (`personalized_recommendations.py`)
10. Basket & delivery threshold optimization (`basket_optimizer.py`)
11. Deal & price drop alert detection (`alert_engine.py`)
12. NLP Chatbot multi-intent verification & unified JSON insights export (`chatbot_engine.py` -> `data/processed/shopping_insights_summary.json`)

---

## 22. Offer & Coupon Impact Evaluator (`data_pipeline/offer_evaluator.py`)

### Purpose
Evaluates active platform offers (`data/processed/processed_offers.csv`) and cart-level coupon threshold policies (`BLINKIT20`, `ZEPTO25`, `INSTA30`, `FMINUTES15`), strictly adhering to `docs/API_CONTRACT.md` Section 2.2 (`price` already reflects the final selling price with offer included; `pre_offer_price = final_selling_price + discount_amount`).
- Exports structured offer impacts (`is_cheapest_or_tied`, `offer_enabled_win`) to `data/processed/offer_analysis.csv`.

---

## 23. NLP AI Grocery Shopping Chatbot (`data_pipeline/chatbot_engine.py`)

### Purpose
Implements the conversational NLP assistant (`SmartCartChatbot`) assigned under Form-1 and SRS Chapter 2 using Scikit-learn `TfidfVectorizer` + cosine similarity intent classification and regex/canonical entity extraction.

### Supported Intents
- `CHEAPEST_PLATFORM` — Finds best platform and cross-store savings for a product.
- `PRICE_PREDICTION` — Invokes `SmartCartPricePredictor.predict_with_buying_advice()` for 7/30-day forecasts and `BUY_NOW` vs `WAIT` guidance.
- `FAKE_DISCOUNT_CHECK` — Audits offered price vs claimed MRP and historical averages.
- `HEALTHY_BUDGET_ALTERNATIVES` — Suggests `HEALTH_FIRST`, `BUDGET_CONSCIOUS`, or `BALANCED` substitutions.
- `BUDGET_PLANNING` — Parses natural-language item quantities and budget limits into optimized basket plans with category spending breakdowns and delivery fee evaluation.
- `ACTIVE_DEALS_ALERTS` — Surfaces top cross-platform deals, active offers, and monitoring alerts.
- Exports sample multi-intent QA traces to `data/processed/chatbot_sample_responses.json`.

### Updated Full-Dataset ML Evaluation (917 Available Observations, Chronological 595 Train / 322 Test)
| Algorithm | MAE (INR) | MSE | RMSE (INR) | R² Score |
|---|---|---|---|---|
| **Linear Regression** | 1.7463 | 6.6912 | 2.5867 | 0.9992 |
| **Decision Tree Regressor** | 1.6459 | 4.9257 | 2.2194 | 0.9994 |
| **Random Forest Regressor** (Selected Best) | **1.5998** | **4.6425** | **2.1546** | **0.9994** |

- **Walk-Forward Time-Series Cross-Validation (4-Fold `TimeSeriesSplit`):** Mean MAE `1.6355 INR`, Mean R² `0.9994`.
- **Per-Product Evaluation Report (`data/processed/ml_model_evaluation_report.csv`):** Overall Mean MAPE `3.18%` across all 6 canonical products (`1.06%` on Tata Tea, `1.25%` on Aashirvaad Atta, `1.64%` on Amul Taaza Milk, `2.76%` on Maggi 2-Minute Noodles, `5.65%` on Tata Salt, `6.72%` on Parle-G Biscuits).

---

## 24. Ethical Web Scraping & Storefront Extraction Pipeline (`data_pipeline/scraper/`)

### Purpose
Implements the `ScraperService` component described in SRS Sections 1.3, 3.3, 6.2, and Figure 5.5 to extract grocery listings from platform HTML pages (`Blinkit`, `Zepto`, `Instamart`, `Flipkart Minutes`) in a compliant, fault-tolerant manner without altering backend or frontend code.

### Module Components
- **`data_pipeline/scraper/compliance.py`:**
  - `RobotsComplianceChecker` (`urllib.robotparser`) checks `robots.txt` prior to any HTTP request.
  - `RateLimiter` enforces configurable per-domain crawl delays.
  - `BotProtectionDetector` halts immediately (`BLOCKED_BY_BOT_PROTECTION`) on HTTP 403/429 or CAPTCHA / Turnstile challenges—strictly refusing to bypass anti-bot controls.
- **`data_pipeline/scraper/parsers.py`:**
  - Platform-specific BeautifulSoup parsers (`BlinkitParser`, `ZeptoParser`, `InstamartParser`, `FlipkartMinutesParser`) extracting product title, brand, pack weight, selling price, MRP strikethrough, offer badge, and stock availability, with Schema.org `application/ld+json` fallback.
- **`data_pipeline/scraper/fetcher.py`:**
  - `PoliteHttpFetcher` supports both live HTTP scraping (via `requests` with compliance checks) and deterministic offline HTML snapshot parsing (`data/raw/html_snapshots/`).
- **`data_pipeline/scraper/scraper_service.py`:**
  - Matches extracted cards to canonical product IDs (`1..6`) via `canonical_matcher.py`, enforces unavailable-price rules (`available=False` -> null price, never `0`), logs unmatched/invalid cards separately, and exports:
    - `data/raw/scraped_listings_raw.csv`
    - `data/processed/scraped_prices_latest.csv`
    - `data/processed/scraped_rejected_listings.csv`
    - `data/processed/scraper_run_log.json`
- **`data_pipeline/scraper/adapters.py`:**
  - `JsonFeedAdapter` for authorized partner/API JSON payloads and `DynamicPlaywrightAdapter` for optional rendered-DOM capture (halting cleanly on missing dependency or anti-bot walls).
- **`data_pipeline/scraper/ingestion.py` & `scheduled_refresh.py`:**
  - `ScrapeIngestionBridge` performs idempotent, change-only accumulation (`inserted`, `updated`, `unchanged`, `stale`) into `data/processed/scraped_price_history.csv` and emits backend-ready deltas to `data/processed/pending_backend_updates.csv`.
- **`data_pipeline/scraper/health_monitor.py`:**
  - `ScraperHealthMonitor` audits selector coverage (24 combinations) and detects anomalous price spikes vs historical baselines, exporting `data/processed/scraper_health_report.json`.
- **`data_pipeline/scraper/live_runner.py` & `data/scraper_targets.json`:**
  - `LiveScraperRunner` executes declarative platform targets across `auto`, `snapshot`, `live`, and `feed` modes (`python data_pipeline/scraper/live_runner.py --mode auto`).

---

## 25. Unified Feed Loader & Automated Model Retraining (`data_pipeline/data_loader.py`, `model_retrainer.py`)

### Purpose
Eliminates static-snapshot isolation by connecting scraped outputs directly to all downstream decision modules and ML retraining.

### Capabilities
- **`data_pipeline/data_loader.py`:**
  - `load_latest_snapshot()` automatically prioritizes `data/processed/scraped_prices_latest.csv` (carrying real scraped MRPs and selling prices) for `SmartRecommendationEngine`, `FakeDiscountDetector`, `SmartBudgetPlanner`, and `SmartAlertEngine`, falling back safely to curated snapshots with provenance tracking.
  - `load_merged_history()` combines historical baseline observations with accumulated scraped history (`data/processed/scraped_price_history.csv`), deduplicating by `(product_id, platform_id, recorded_at)`.
- **`data_pipeline/model_retrainer.py`:**
  - `ModelRetrainer` evaluates price distribution drift (`check_data_drift()`), runs Champion-Challenger chronological retraining (`retrain_and_version()`), updates `models/price_prediction_model.pkl`, and records version audits in `models/model_versions.json`.

---

## 26. Backend Collector Feeds, Non-Demo Genuine Ingestion & Strict Future-Horizon Benchmark

### Purpose
Ensures Ayushi's data, scraping, and ML components plug directly into Chahak's `smartcart-backend` collectors/monitors and Abhay's React frontend without modifying a single backend or frontend file.

### New Modules & Contracts
- **Per-Platform Collector Feed Exporter (`data_pipeline/scraper/collector_feed_exporter.py`):**
  - Exports `data/processed/feeds/{blinkit,zepto,instamart,flipkart_minutes}_feed.json` formatted for `smartcart-backend/backend/app/collectors/base.py` (`SMARTCART_<PLATFORM>_FEED_FILE`) with `product_id`, `name`, `brand`, `quantity`, `unit`, `price`, `mrp`, `discount_amount`, `available`, `currency`, `observed_at`, `source`, and `pincode` (`302017`).
- **Genuine Non-Demo Ingestion (`data_pipeline/manual_or_live_ingest.py` & `data/raw/real_observations_template.csv`):**
  - Accepts real `manual` (observed directly in platform apps) or `authorized` observations, enforces catalog brand/pack matching and non-future UTC timestamps, appends to `data/processed/genuine_price_history.csv` (strictly isolated from demo files), and regenerates backend feeds.
- **Strict Future-Horizon & Naive Baseline Benchmark (`data_pipeline/genuine_ml_pipeline.py`):**
  - Builds strictly forward-looking training pairs (`target_recorded_at > recorded_at`) and benchmarks Ridge, Decision Tree, and Random Forest regressors against a Naive Persistence Baseline (`data/processed/future_horizon_benchmark.json`), while enforcing minimum genuine sample checks (`source in ('manual', 'authorized')`) when evaluating production readiness.
- **Read-Only Contract Verifier (`data_pipeline/integration_contract_check.py`):**
  - Verifies exported collector feeds and `models/price_prediction_model.pkl` directly against `app.collectors.base` and `app.services.prediction_service`, writing `data/processed/integration_readiness_report.json`.




