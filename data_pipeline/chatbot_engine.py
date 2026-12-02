"""NLP-Based AI Grocery Shopping Chatbot Engine for SmartCart AI.

Role: Ayushi Shukla (23ESKCS039) - AI Lead, NLP, Recommendation Engine, Chatbot & Budget Planner
Form-1 Role Specification & SRS Chapter 2 ("Planned: price prediction, AI chatbot, smart recommendations")

Capabilities:
1. TF-IDF + Cosine Similarity NLP Intent Classifier combined with entity-aware routing.
2. Natural-language Entity Extractor:
   - Canonical Grocery Products (including synonyms: atta/flour, milk/taaza, chai/tea, etc.)
   - Quick-Commerce Platforms (Blinkit, Zepto, Instamart, Flipkart Minutes)
   - Basket Quantities & Budget Constraints (e.g., "plan budget 500 for 2 milk and 1 atta")
   - Forecast Horizons (7 days / 30 days)
   - Offered Prices & Claimed MRPs for Fake Discount Verification
3. Orchestrates real analytics from SmartCart AI's ML & Decision modules:
   - SmartRecommendationEngine (cheapest platform & buy advice)
   - SmartCartPricePredictor (7/30-day forecasts & Buy-Now vs Wait)
   - FakeDiscountDetector (fake discount / price-hike auditing)
   - PersonalizedRecommendationEngine (healthy & budget substitutes)
   - SmartBudgetPlanner & AdvancedBasketOptimizer (basket optimization + delivery fees)
   - SmartAlertEngine & OfferEvaluator (deals, price-drop alerts, coupons)
4. Exports sample multi-intent conversation transcripts to data/processed/chatbot_sample_responses.json.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
import re
import sys
from typing import Any, Dict, List, Optional, Tuple
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

DATA_DIR = BASE_DIR / "data"
PROCESSED_DIR = DATA_DIR / "processed"
MODELS_DIR = BASE_DIR / "models"
HISTORICAL_CLEAN_CSV = PROCESSED_DIR / "historical_prices_clean.csv"
MODEL_PATH = MODELS_DIR / "price_prediction_model.pkl"
CHATBOT_SAMPLE_JSON = PROCESSED_DIR / "chatbot_sample_responses.json"

from data_pipeline.recommendation_engine import SmartRecommendationEngine, PRODUCT_CATALOG, PLATFORM_CATALOG
from data_pipeline.price_prediction_model import SmartCartPricePredictor
from data_pipeline.fake_discount_detector import FakeDiscountDetector
from data_pipeline.personalized_recommendations import PersonalizedRecommendationEngine
from data_pipeline.budget_planner import SmartBudgetPlanner
from data_pipeline.basket_optimizer import AdvancedBasketOptimizer
from data_pipeline.alert_engine import SmartAlertEngine
from data_pipeline.offer_evaluator import OfferEvaluator

# NLP Intent Training Corpus
INTENT_TRAINING_SAMPLES: Dict[str, List[str]] = {
    "CHEAPEST_PLATFORM": [
        "where is milk cheapest",
        "which platform has lowest price for atta",
        "best price for tata salt across blinkit zepto",
        "compare prices for parle g biscuits",
        "where should i buy maggi noodles",
        "cheapest app for tata tea",
        "find best store and savings for milk",
    ],
    "PRICE_PREDICTION": [
        "predict milk price for next 7 days",
        "forecast tata salt price for 30 days",
        "will atta price drop next week",
        "future price trend for maggi",
        "should i buy now or wait for tata tea",
        "price prediction for next month",
        "buy now or wait decision for milk",
    ],
    "FAKE_DISCOUNT_CHECK": [
        "is this discount fake or genuine",
        "verify discount for milk at 71 mrp 85",
        "check if atta sale on blinkit is real",
        "detect artificial price hike on zepto",
        "is 20 percent off a fake discount",
        "audit offer price vs historical average",
    ],
    "HEALTHY_BUDGET_ALTERNATIVES": [
        "suggest healthier alternative for maggi",
        "healthy substitute for parle g biscuits",
        "low sodium option for tata salt",
        "cheaper brand substitute for aashirvaad atta",
        "personalized healthy recommendations",
        "budget alternative for milk",
    ],
    "BUDGET_PLANNING": [
        "plan budget of 500 for 2 milk and 1 atta",
        "optimize my grocery basket under 400",
        "can i buy 1 atta 2 milk 1 salt within 500 budget",
        "calculate basket total with delivery fees",
        "monthly grocery budget planner",
        "cheapest cart for my shopping list",
    ],
    "ACTIVE_DEALS_ALERTS": [
        "show best deals today",
        "any price drop alerts",
        "active offers and coupons available",
        "what are the top discounts right now",
        "notify me about grocery deals",
    ],
    "GREETING_OR_HELP": [
        "hello",
        "hi smartcart",
        "help me",
        "what can you do",
        "how does smartcart ai work",
    ],
}

# Product Synonyms & Alias Patterns
PRODUCT_ALIASES: Dict[int, List[str]] = {
    1: ["amul taaza milk", "amul milk", "taaza milk", "milk", "doodh"],
    2: ["aashirvaad atta", "aashirvaad", "atta", "wheat flour", "flour"],
    3: ["tata salt", "salt", "namak"],
    4: ["tata tea", "tea", "chai", "tea leaves"],
    5: ["maggi 2-minute noodles", "maggi noodles", "maggi", "noodles"],
    6: ["parle-g biscuits", "parle g", "parle-g", "biscuits", "biscuit"],
}

PLATFORM_ALIASES: Dict[int, List[str]] = {
    1: ["blinkit"],
    2: ["zepto"],
    3: ["instamart", "swiggy instamart", "swiggy"],
    4: ["flipkart minutes", "flipkart"],
}


class SmartCartChatbot:
    """NLP-powered grocery shopping assistant integrated with SmartCart AI modules."""

    def __init__(self) -> None:
        # Build TF-IDF intent classifier
        self._corpus_texts: List[str] = []
        self._corpus_labels: List[str] = []
        for intent, phrases in INTENT_TRAINING_SAMPLES.items():
            for phrase in phrases:
                self._corpus_texts.append(phrase)
                self._corpus_labels.append(intent)

        self.vectorizer = TfidfVectorizer(ngram_range=(1, 2), lowercase=True)
        self._tfidf_matrix = self.vectorizer.fit_transform(self._corpus_texts)

        # Initialize analytical engines
        self.rec_engine = SmartRecommendationEngine()
        self.discount_detector = FakeDiscountDetector()
        self.personalized_engine = PersonalizedRecommendationEngine()
        self.budget_planner = SmartBudgetPlanner()
        self.basket_optimizer = AdvancedBasketOptimizer(self.budget_planner)
        self.alert_engine = SmartAlertEngine()
        self.offer_evaluator = OfferEvaluator()

        # Load ML price predictor if available
        self.predictor: Optional[SmartCartPricePredictor] = None
        if MODEL_PATH.exists():
            try:
                self.predictor = SmartCartPricePredictor.load(MODEL_PATH)
            except Exception as exc:
                logger.warning(f"Could not load ML predictor in chatbot: {exc}")

        self.historical_df = (
            pd.read_csv(HISTORICAL_CLEAN_CSV) if HISTORICAL_CLEAN_CSV.exists() else pd.DataFrame()
        )
        self.conversation_history: List[Dict[str, Any]] = []

    def classify_intent(self, query: str) -> Tuple[str, float]:
        """Classify user query intent using TF-IDF similarity plus keyword signals."""
        q = query.strip().lower()
        if not q:
            return "GREETING_OR_HELP", 1.0

        # Direct high-precision keyword rules
        if any(w in q for w in ["fake", "scam", "genuine", "mrp", "hike", "disguised"]):
            return "FAKE_DISCOUNT_CHECK", 0.95
        if any(w in q for w in ["budget", "basket", "cart", "within rs", "under rs", "under inr", "plan "]):
            return "BUDGET_PLANNING", 0.92
        if any(w in q for w in ["predict", "forecast", "buy now or wait", "will price", "future price", "next 7", "next 30"]):
            return "PRICE_PREDICTION", 0.92
        if any(w in q for w in ["alternative", "substitute", "healthier", "healthy", "low sodium", "swap"]):
            return "HEALTHY_BUDGET_ALTERNATIVES", 0.92
        if any(w in q for w in ["deal", "deals", "alert", "alerts", "price drop", "coupon", "offer"]):
            return "ACTIVE_DEALS_ALERTS", 0.90
        if q in {"hi", "hello", "hey", "help"} or "what can you do" in q:
            return "GREETING_OR_HELP", 0.95

        # Fall back to TF-IDF Cosine Similarity
        query_vec = self.vectorizer.transform([q])
        sims = cosine_similarity(query_vec, self._tfidf_matrix).flatten()
        best_idx = int(np.argmax(sims))
        best_score = float(sims[best_idx])
        best_intent = self._corpus_labels[best_idx]

        if best_score < 0.15:
            # Default to cheapest comparison if product is mentioned, else help
            if self.extract_products(q):
                return "CHEAPEST_PLATFORM", 0.65
            return "GREETING_OR_HELP", 0.50

        return best_intent, round(best_score, 3)

    def extract_products(self, query: str) -> List[Dict[str, int]]:
        """Extract canonical product IDs and quantities mentioned in natural language."""
        q = query.lower()
        found: List[Dict[str, int]] = []
        seen_ids = set()

        for p_id, aliases in PRODUCT_ALIASES.items():
            # Sort aliases longest first to match 'amul taaza milk' before 'milk'
            for alias in sorted(aliases, key=len, reverse=True):
                pattern = rf"(?:(\d+)\s*(?:x|packets|packs|kg|l)?\s+)?\b{re.escape(alias)}\b"
                match = re.search(pattern, q)
                if match and p_id not in seen_ids:
                    qty = int(match.group(1)) if match.group(1) else 1
                    found.append({"product_id": p_id, "quantity": max(1, qty)})
                    seen_ids.add(p_id)
                    break

        return found

    def extract_platform(self, query: str) -> Optional[int]:
        """Extract canonical platform_id if mentioned."""
        q = query.lower()
        for plat_id, aliases in PLATFORM_ALIASES.items():
            for alias in aliases:
                if re.search(rf"\b{re.escape(alias)}\b", q):
                    return plat_id
        return None

    def extract_budget(self, query: str) -> Optional[float]:
        """Extract monetary budget limit from query text."""
        q = query.lower()
        patterns = [
            r"(?:budget|under|within|limit|max|rs\.?|inr|₹)\s*(?:of|is|:)?\s*(\d+(?:\.\d+)?)",
            r"(\d+(?:\.\d+)?)\s*(?:rs|inr|rupees|budget)",
        ]
        for pat in patterns:
            m = re.search(pat, q)
            if m:
                val = float(m.group(1))
                if val > 0:
                    return val
        return None

    def extract_days_horizon(self, query: str) -> int:
        """Extract supported forecast horizon (7 or 30 days)."""
        q = query.lower()
        if "30" in q or "month" in q:
            return 30
        return 7

    def extract_price_and_mrp(self, query: str) -> Tuple[Optional[float], Optional[float]]:
        """Extract offered price and claimed MRP for discount checking."""
        q = query.lower()
        mrp_match = re.search(r"mrp\s*(?:of|is|:)?\s*(?:rs\.?|inr|₹)?\s*(\d+(?:\.\d+)?)", q)
        price_match = re.search(r"(?:price|at|for|selling)\s*(?:rs\.?|inr|₹)?\s*(\d+(?:\.\d+)?)", q)
        offered = float(price_match.group(1)) if price_match else None
        mrp = float(mrp_match.group(1)) if mrp_match else None
        return offered, mrp

    def _get_history_for_prediction(self, product_id: int, platform_id: int) -> List[Dict[str, Any]]:
        """Retrieve valid historical prices for ML forecasting."""
        if self.historical_df.empty:
            return []
        sub = self.historical_df[
            (self.historical_df["product_id"] == product_id)
            & (self.historical_df["platform_id"] == platform_id)
        ].sort_values("recorded_at")
        avail = sub[sub["available"].astype(str).str.lower().isin(["true", "1", "yes"])]
        avail = avail[avail["price"].notna() & (avail["price"] > 0)]
        return [
            {"recorded_at": str(r["recorded_at"]), "price": float(r["price"])}
            for _, r in avail.tail(15).iterrows()
        ]

    def ask(self, query: str) -> Dict[str, Any]:
        """Process a natural-language user query and return a structured AI response."""
        if not isinstance(query, str) or not query.strip():
            raise ValueError("Query must be a non-empty string.")

        intent, confidence = self.classify_intent(query)
        products = self.extract_products(query)
        platform_id = self.extract_platform(query)
        budget = self.extract_budget(query)
        days = self.extract_days_horizon(query)

        entities = {
            "products": products,
            "platform_id": platform_id,
            "budget": budget,
            "days": days,
        }

        reply = ""
        payload: Dict[str, Any] = {}

        if intent == "CHEAPEST_PLATFORM":
            target_pid = products[0]["product_id"] if products else 1
            rec = self.rec_engine.get_product_recommendation(target_pid)
            payload = rec
            if rec.get("decision") == "UNAVAILABLE":
                reply = rec["recommendation"]
            else:
                reply = (
                    f"{rec['summary']} Advice: {rec['timing_advice']}."
                )

        elif intent == "PRICE_PREDICTION":
            target_pid = products[0]["product_id"] if products else 1
            target_plat = platform_id or 2  # Default to Zepto (often cheapest) or Blinkit
            history = self._get_history_for_prediction(target_pid, target_plat)
            # If requested platform has <2 points (e.g., Tata Tea on Flipkart Minutes), fall back to Blinkit
            if len(history) < 2:
                target_plat = 1
                history = self._get_history_for_prediction(target_pid, target_plat)

            if self.predictor is not None and len(history) >= 2:
                advice = self.predictor.predict_with_buying_advice(
                    product_id=target_pid,
                    platform_id=target_plat,
                    history=history,
                    days=days,
                )
                prod_name = PRODUCT_CATALOG[target_pid]["name"]
                plat_name = PLATFORM_CATALOG[target_plat]
                payload = advice
                reply = (
                    f"{days}-Day ML Forecast for {prod_name} on {plat_name}: "
                    f"Current INR {advice['current_price']:.2f} -> Projected Avg INR {advice['avg_predicted_price']:.2f} "
                    f"({advice['expected_change_pct']:+.1f}%). Recommendation: {advice['decision']} — {advice['reason']}"
                )
            else:
                reply = "ML price prediction model or sufficient price history is currently unavailable."

        elif intent == "FAKE_DISCOUNT_CHECK":
            target_pid = products[0]["product_id"] if products else 1
            target_plat = platform_id or 1
            offered, mrp = self.extract_price_and_mrp(query)
            if offered is None:
                # Default to current snapshot price
                snap = self.rec_engine.get_cheapest_platform(target_pid)
                offered = snap.get("highest_price") or 70.0
            res = self.discount_detector.verify_discount(
                product_id=target_pid,
                platform_id=target_plat,
                offered_price=offered,
                claimed_mrp=mrp,
            )
            payload = res
            reply = f"[{res['discount_status']} | Risk: {res['fake_discount_risk_score']}%] {res['verdict']}"

        elif intent == "HEALTHY_BUDGET_ALTERNATIVES":
            target_pid = products[0]["product_id"] if products else 5
            q_lower = query.lower()
            if any(w in q_lower for w in ["cheap", "budget", "save", "affordable"]):
                profile = "BUDGET_CONSCIOUS"
            elif any(w in q_lower for w in ["health", "healthy", "nutrition", "sodium", "fibre", "fiber"]):
                profile = "HEALTH_FIRST"
            else:
                profile = "BALANCED"

            cheapest_info = self.rec_engine.get_cheapest_platform(target_pid)
            base_price = cheapest_info.get("cheapest_price") or 50.0
            alts = self.personalized_engine.get_alternatives_for_product(
                product_id=target_pid, base_price=base_price, profile=profile
            )
            payload = {"profile": profile, "alternatives": alts}
            alt_lines = [
                f"{a['alternative_name']} ({a['recommendation_type']}, Est. INR {a['estimated_price']:.2f}: {a['health_benefit']})"
                for a in alts
            ]
            reply = (
                f"Personalized {profile} alternatives for {PRODUCT_CATALOG[target_pid]['name']}: "
                + "; ".join(alt_lines)
            )

        elif intent == "BUDGET_PLANNING":
            basket = products if products else [
                {"product_id": 1, "quantity": 2},
                {"product_id": 2, "quantity": 1},
            ]
            limit = budget if budget is not None else 500.0
            plan = self.budget_planner.plan_budget(basket, monthly_budget=limit)
            opt = self.basket_optimizer.optimize_basket(basket, monthly_budget=limit)
            payload = {"budget_plan": plan, "delivery_optimization": opt}
            if plan["status"] == "SUCCESS":
                reply = (
                    f"Budget Plan (Limit: INR {limit:.2f}): Best store is {plan['optimal_platform']} "
                    f"with item subtotal INR {plan['optimal_platform_cost']:.2f} ({plan['budget_status']}, "
                    f"remaining INR {plan['remaining_budget']:.2f}). "
                    f"With delivery fees factored: {opt.get('strategy_summary', '')}"
                )
            else:
                reply = plan.get("message", "Could not fulfill basket on a single store.")

        elif intent == "ACTIVE_DEALS_ALERTS":
            deals = self.rec_engine.get_best_deal_products(top_n=3)
            offers = self.offer_evaluator.get_active_offers()
            alerts = self.alert_engine.generate_active_alerts()
            payload = {"top_deals": deals, "active_offers": offers, "alerts_count": len(alerts)}
            top_strs = [f"{d['product_name']} on {d['cheapest_platform']} (Save {d['potential_savings_pct']}%)" for d in deals]
            reply = (
                f"Top Active Deals: {'; '.join(top_strs)}. "
                f"Also found {len(offers)} platform promo offers and {len(alerts)} active monitoring alerts."
            )

        else:
            payload = {
                "supported_intents": list(INTENT_TRAINING_SAMPLES.keys()),
                "products": [meta["name"] for meta in PRODUCT_CATALOG.values()],
            }
            reply = (
                "Hello! I am SmartCart AI Assistant. Ask me about cheapest grocery platforms, "
                "7/30-day ML price predictions, fake discount checks, healthier/budget alternatives, "
                "monthly basket planning, or today's top deals!"
            )

        response = {
            "query": query,
            "intent": intent,
            "confidence": confidence,
            "entities": entities,
            "reply": reply,
            "data": payload,
        }
        self.conversation_history.append({"query": query, "intent": intent, "reply": reply})
        return response

    def export_sample_qa(self, output_path: Optional[Path] = None) -> List[Dict[str, Any]]:
        """Run sample queries covering all intents and save JSON transcript."""
        sample_queries = [
            "Where is Amul milk cheapest?",
            "Predict Tata Salt price for next 7 days",
            "Is Amul milk at price 71 with MRP 85 a fake discount on Blinkit?",
            "Suggest healthier alternative for Maggi noodles",
            "Plan budget of 500 for 2 milk and 1 atta",
            "Show best deals today",
        ]
        transcripts = [self.ask(q) for q in sample_queries]
        save_path = output_path or CHATBOT_SAMPLE_JSON
        save_path.parent.mkdir(parents=True, exist_ok=True)
        # Keep concise JSON summary for export
        serializable = [
            {
                "query": t["query"],
                "intent": t["intent"],
                "confidence": t["confidence"],
                "entities": t["entities"],
                "reply": t["reply"],
            }
            for t in transcripts
        ]
        with open(save_path, "w", encoding="utf-8") as f:
            json.dump(serializable, f, indent=2)
        logger.info(f"Saved {len(serializable)} chatbot sample QA responses to {save_path}")
        return transcripts


def ask_chatbot(query: str) -> Dict[str, Any]:
    """Stateless helper function to ask SmartCart AI chatbot a question."""
    bot = SmartCartChatbot()
    return bot.ask(query)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print("=" * 65)
    print("SmartCart AI: NLP Shopping Assistant (Ayushi Shukla - 23ESKCS039)")
    print("=" * 65)
    bot = SmartCartChatbot()
    results = bot.export_sample_qa()
    for r in results:
        print(f"\nUser: {r['query']}")
        print(f"Intent: {r['intent']} ({r['confidence']})")
        print(f"Bot: {r['reply']}")
