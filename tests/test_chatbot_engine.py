"""Unit tests for NLP AI Grocery Shopping Chatbot Engine.

Role: Ayushi Shukla (23ESKCS039) - AI Lead, NLP, Recommendation Engine, Chatbot & Budget Planner
"""

import json
import unittest
from pathlib import Path

from data_pipeline.chatbot_engine import SmartCartChatbot, ask_chatbot, CHATBOT_SAMPLE_JSON


class TestSmartCartChatbot(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.bot = SmartCartChatbot()

    def test_empty_query_raises(self):
        """Empty or non-string queries must raise ValueError."""
        with self.assertRaises(ValueError):
            self.bot.ask("")

        with self.assertRaises(ValueError):
            self.bot.ask("   ")

    def test_cheapest_platform_intent(self):
        """Query asking cheapest platform for milk must resolve product 1 and return reply."""
        res = self.bot.ask("Where is Amul milk cheapest?")
        self.assertEqual(res["intent"], "CHEAPEST_PLATFORM")
        self.assertTrue(len(res["entities"]["products"]) >= 1)
        self.assertEqual(res["entities"]["products"][0]["product_id"], 1)
        self.assertIn("Amul Taaza Milk", res["reply"])

    def test_price_prediction_intent(self):
        """Forecast query must invoke ML predictor and return Buy-Now/Wait guidance."""
        res = self.bot.ask("Predict Tata Salt price for next 7 days")
        self.assertEqual(res["intent"], "PRICE_PREDICTION")
        self.assertEqual(res["entities"]["days"], 7)
        self.assertIn("Forecast", res["reply"])
        self.assertIn("predictions", res["data"])
        self.assertEqual(len(res["data"]["predictions"]), 7)

    def test_fake_discount_check_intent(self):
        """Discount verification query must extract price and MRP and run detector."""
        res = self.bot.ask("Is Amul milk at price 71 with MRP 85 a fake discount on Blinkit?")
        self.assertEqual(res["intent"], "FAKE_DISCOUNT_CHECK")
        self.assertEqual(res["entities"]["platform_id"], 1)
        self.assertEqual(res["data"]["discount_status"], "FAKE_DISCOUNT")
        self.assertTrue(res["data"]["is_fake_discount"])

    def test_healthy_alternatives_intent(self):
        """Healthy substitute query must route to HEALTH_FIRST profile."""
        res = self.bot.ask("Suggest healthier alternative for Maggi noodles")
        self.assertEqual(res["intent"], "HEALTHY_BUDGET_ALTERNATIVES")
        self.assertEqual(res["data"]["profile"], "HEALTH_FIRST")
        self.assertGreater(len(res["data"]["alternatives"]), 0)

    def test_budget_planning_entity_extraction_and_response(self):
        """Multi-item budget query must extract quantities, product IDs, and budget limit."""
        res = self.bot.ask("Plan budget of 500 for 2 milk and 1 atta")
        self.assertEqual(res["intent"], "BUDGET_PLANNING")
        self.assertEqual(res["entities"]["budget"], 500.0)
        prods = {p["product_id"]: p["quantity"] for p in res["entities"]["products"]}
        self.assertEqual(prods[1], 2)
        self.assertEqual(prods[2], 1)
        self.assertIn("Budget Plan", res["reply"])

    def test_active_deals_alerts_intent(self):
        """Deals query must return top deals and alerts."""
        res = self.bot.ask("Show best deals today")
        self.assertEqual(res["intent"], "ACTIVE_DEALS_ALERTS")
        self.assertGreater(len(res["data"]["top_deals"]), 0)

    def test_greeting_intent_and_history_tracking(self):
        """Greeting must return helpful guidance and track conversation history."""
        res = self.bot.ask("hello")
        self.assertEqual(res["intent"], "GREETING_OR_HELP")
        self.assertIn("SmartCart AI Assistant", res["reply"])
        self.assertGreater(len(self.bot.conversation_history), 0)

    def test_export_sample_qa_and_stateless_helper(self):
        """Verify sample QA JSON export and stateless ask_chatbot helper."""
        transcripts = self.bot.export_sample_qa()
        self.assertGreaterEqual(len(transcripts), 6)
        self.assertTrue(CHATBOT_SAMPLE_JSON.exists())

        with open(CHATBOT_SAMPLE_JSON, "r", encoding="utf-8") as f:
            loaded = json.load(f)
        self.assertEqual(len(loaded), len(transcripts))

        stateless = ask_chatbot("cheapest price for tata tea")
        self.assertEqual(stateless["intent"], "CHEAPEST_PLATFORM")


if __name__ == "__main__":
    unittest.main()
