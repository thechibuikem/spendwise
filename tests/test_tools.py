"""
Unit tests for spendwise tools, chat orchestration, and categorizer.

Run with:
    python -m pytest tests/test_tools.py -v

Uses the MockProvider — no AWS credentials needed.
"""

import json
import os
import sys
import tempfile
from pathlib import Path

import pandas as pd
import pytest

# Point the app at a temp DB so tests don't touch spendwise.db
_tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
os.environ["_SPENDWISE_TEST_DB"] = _tmp_db.name

# Patch DB_PATH before any spendwise import
import spendwise.db as _db_module
_db_module.DB_PATH = Path(_tmp_db.name)

from spendwise.db import init_db, insert_transactions, clear_transactions, Transaction
from spendwise.categorizer import categorize, categorize_many
from spendwise.tools import call_tool
from spendwise.chat import run_chat
from spendwise.ai.mock import MockProvider


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

SAMPLE_CSV = Path(__file__).parent / "sample_transactions.csv"


@pytest.fixture(autouse=True)
def fresh_db():
    """Reset the DB before every test."""
    init_db()
    clear_transactions()
    yield
    clear_transactions()


def _load_sample():
    """Insert all rows from the sample CSV."""
    from spendwise.categorizer import categorize
    df = pd.read_csv(SAMPLE_CSV)
    rows = []
    for _, r in df.iterrows():
        rows.append(Transaction(
            date=str(r["date"]),
            description=str(r["description"]),
            amount=float(r["amount"]),
            category=categorize(str(r["description"])),
        ))
    insert_transactions(rows)


# ---------------------------------------------------------------------------
# Categorizer tests
# ---------------------------------------------------------------------------

class TestCategorizer:
    def test_food_keywords(self):
        assert categorize("Cafeteria lunch") == "Food"
        assert categorize("Suya at night market") == "Food"
        assert categorize("Indomie noodles x6") == "Food"
        assert categorize("Canteen rice and stew") == "Food"

    def test_transport_keywords(self):
        assert categorize("Bus fare to campus") == "Transportation"
        assert categorize("Uber ride home") == "Transportation"
        assert categorize("Keke napep to market") == "Transportation"
        assert categorize("Bolt ride to airport") == "Transportation"

    def test_utilities_keywords(self):
        assert categorize("MTN data subscription") == "Utilities"
        assert categorize("NEPA electricity bill") == "Utilities"
        assert categorize("Airtel airtime recharge") == "Utilities"
        assert categorize("DSTv subscription renewal") == "Utilities"

    def test_education_keywords(self):
        assert categorize("Textbook – Engineering Mathematics") == "Education"
        assert categorize("Exam registration fee") == "Education"
        assert categorize("Library printing fee") == "Education"
        assert categorize("Tuition payment installment") == "Education"

    def test_entertainment_keywords(self):
        assert categorize("Cinema ticket – new Marvel film") == "Entertainment"
        assert categorize("Netflix subscription") == "Entertainment"
        assert categorize("Party at student union") == "Entertainment"

    def test_other_fallback(self):
        assert categorize("Random unexplained charge") == "Other"

    def test_categorize_many(self):
        descriptions = ["Bus fare", "Suya", "Netflix"]
        result = categorize_many(descriptions)
        assert result == ["Transportation", "Food", "Entertainment"]


# ---------------------------------------------------------------------------
# Tools tests
# ---------------------------------------------------------------------------

class TestTools:
    def test_total_spending_all(self):
        _load_sample()
        result = json.loads(call_tool("total_spending", {"period": "all"}))
        assert "total" in result
        assert result["count"] > 0
        assert "₦" in result["total"]

    def test_total_spending_no_data(self):
        result = json.loads(call_tool("total_spending", {"period": "all"}))
        assert "error" in result

    def test_spending_by_category(self):
        _load_sample()
        result = json.loads(call_tool("spending_by_category", {"period": "all"}))
        assert "breakdown" in result
        cats = set(result["breakdown"].keys())
        # Sample has Food, Transportation, etc.
        assert len(cats) >= 3

    def test_top_transactions(self):
        _load_sample()
        result = json.loads(call_tool("top_transactions", {"n": 3, "period": "all"}))
        assert "transactions" in result
        assert len(result["transactions"]) == 3
        # First should be the tuition payment (₦45,000)
        assert "45" in result["transactions"][0]["amount"]

    def test_monthly_summary(self):
        _load_sample()
        result = json.loads(call_tool("monthly_summary", {}))
        assert "months" in result
        assert len(result["months"]) >= 2  # Oct + Nov + Dec

    def test_average_daily_spending(self):
        _load_sample()
        result = json.loads(call_tool("average_daily_spending", {"period": "all"}))
        assert "average_daily" in result
        assert "₦" in result["average_daily"]

    def test_search_transactions(self):
        _load_sample()
        result = json.loads(call_tool("search_transactions", {"keyword": "Uber"}))
        assert result["count"] > 0
        for tx in result["matches"]:
            assert "uber" in tx["description"].lower()

    def test_unknown_tool_raises(self):
        with pytest.raises(ValueError, match="Unknown tool"):
            call_tool("nonexistent_tool", {})

    def test_category_filter(self):
        _load_sample()
        result = json.loads(call_tool(
            "total_spending", {"period": "all", "category": "Food"}
        ))
        assert "total" in result
        # Should be less than the all-category total
        all_result = json.loads(call_tool("total_spending", {"period": "all"}))
        food_val = float(result["total"].replace("₦", "").replace(",", ""))
        all_val = float(all_result["total"].replace("₦", "").replace(",", ""))
        assert food_val < all_val


# ---------------------------------------------------------------------------
# Chat tests
# ---------------------------------------------------------------------------

class TestChat:
    def test_chat_calls_tool_for_spending_question(self):
        _load_sample()
        provider = MockProvider()
        reply, history = run_chat("How much did I spend this month?", [], provider)
        # Reply must reference a Naira amount (not invented)
        assert "₦" in reply or "error" in reply.lower()

    def test_chat_history_grows(self):
        _load_sample()
        provider = MockProvider()
        history = []
        _, history = run_chat("What are my top transactions?", history, provider)
        # At minimum: user message, assistant tool_use, user tool_result, assistant text
        assert len(history) >= 2

    def test_chat_fallback_on_unknown_question(self):
        provider = MockProvider()
        reply, _ = run_chat("Tell me a joke", [], provider)
        # Mock returns a canned help text — should not crash
        assert isinstance(reply, str)
        assert len(reply) > 0

    def test_chat_no_data_handled_gracefully(self):
        """With no transactions, tools return an error; chat must still return text."""
        provider = MockProvider()
        reply, _ = run_chat("How much did I spend this month?", [], provider)
        assert isinstance(reply, str)


# ---------------------------------------------------------------------------
# DB / Pydantic validation tests
# ---------------------------------------------------------------------------

class TestDB:
    def test_invalid_category_rejected(self):
        with pytest.raises(Exception):
            Transaction(
                date="2026-10-01",
                description="Test",
                amount=100,
                category="Gambling",
            )

    def test_negative_amount_rejected(self):
        with pytest.raises(Exception):
            Transaction(
                date="2026-10-01",
                description="Test",
                amount=-500,
                category="Food",
            )

    def test_bad_date_rejected(self):
        with pytest.raises(Exception):
            Transaction(
                date="not-a-date",
                description="Test",
                amount=100,
                category="Food",
            )

    def test_insert_and_fetch(self):
        init_db()
        t = Transaction(date="2026-10-01", description="Test lunch", amount=800, category="Food")
        insert_transactions([t])
        from spendwise.db import fetch_all
        df = fetch_all()
        assert len(df) == 1
        assert df.iloc[0]["description"] == "Test lunch"
