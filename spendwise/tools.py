"""
Python tools the AI assistant calls to answer spending questions.

Design contract
---------------
Every tool accepts plain Python arguments and returns a dict that the AI
includes verbatim in its answer.  No tool invents numbers; every value is
derived from the live transaction data in the database.

Tool registry
-------------
TOOLS        — list of OpenAI-style function-call schemas (used by the AI provider)
call_tool()  — dispatcher: given a tool name + arguments, runs the matching function
"""

from __future__ import annotations

import calendar
import json
from datetime import date, datetime
from typing import Any

import pandas as pd

from spendwise.db import fetch_all

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _load() -> pd.DataFrame:
    df = fetch_all()
    if df.empty:
        return df
    df["date"] = pd.to_datetime(df["date"])
    return df


def _fmt(amount: float) -> str:
    return f"₦{amount:,.2f}"


# ---------------------------------------------------------------------------
# Individual tool functions
# ---------------------------------------------------------------------------

def total_spending(period: str = "all", category: str | None = None) -> dict[str, Any]:
    """
    Return total spending for a period.

    period: "all" | "this_month" | "last_month" | "YYYY-MM"
    category: optional filter (e.g. "Food")
    """
    df = _load()
    if df.empty:``
        return {"error": "No transactions loaded."}

    today = date.today()

    if period == "this_month":
        mask = (df["date"].dt.year == today.year) & (df["date"].dt.month == today.month)
        label = today.strftime("%B %Y")
    elif period == "last_month":
        first_of_this = today.replace(day=1)
        last_month_end = first_of_this - pd.Timedelta(days=1)
        mask = (
            (df["date"].dt.year == last_month_end.year)
            & (df["date"].dt.month == last_month_end.month)
        )
        label = last_month_end.strftime("%B %Y")
    elif period != "all":
        # Try YYYY-MM
        try:
            dt = datetime.strptime(period, "%Y-%m")
            mask = (df["date"].dt.year == dt.year) & (df["date"].dt.month == dt.month)
            label = dt.strftime("%B %Y")
        except ValueError:
            return {"error": f"Unknown period '{period}'. Use 'all', 'this_month', 'last_month', or 'YYYY-MM'."}
    else:
        mask = pd.Series([True] * len(df), index=df.index)
        label = "all time"

    subset = df[mask]
    if category:
        subset = subset[subset["category"].str.lower() == category.lower()]
        label += f" / {category}"

    if subset.empty:
        return {"total": _fmt(0), "label": label, "count": 0}

    return {
        "total": _fmt(subset["amount"].sum()),
        "count": len(subset),
        "label": label,
    }


def spending_by_category(period: str = "this_month") -> dict[str, Any]:
    """
    Break down spending by category for a period.

    period: same options as total_spending
    """
    df = _load()
    if df.empty:
        return {"error": "No transactions loaded."}

    today = date.today()

    if period == "this_month":
        mask = (df["date"].dt.year == today.year) & (df["date"].dt.month == today.month)
        label = today.strftime("%B %Y")
    elif period == "last_month":
        first_of_this = today.replace(day=1)
        last_month_end = first_of_this - pd.Timedelta(days=1)
        mask = (
            (df["date"].dt.year == last_month_end.year)
            & (df["date"].dt.month == last_month_end.month)
        )
        label = last_month_end.strftime("%B %Y")
    elif period != "all":
        try:
            dt = datetime.strptime(period, "%Y-%m")
            mask = (df["date"].dt.year == dt.year) & (df["date"].dt.month == dt.month)
            label = dt.strftime("%B %Y")
        except ValueError:
            return {"error": f"Unknown period '{period}'."}
    else:
        mask = pd.Series([True] * len(df), index=df.index)
        label = "all time"

    subset = df[mask]
    if subset.empty:
        return {"breakdown": {}, "label": label}

    grouped = subset.groupby("category")["amount"].sum().sort_values(ascending=False)
    total = grouped.sum()

    breakdown = {
        cat: {
            "amount": _fmt(amt),
            "pct": f"{amt / total * 100:.1f}%",
        }
        for cat, amt in grouped.items()
    }
    return {"breakdown": breakdown, "total": _fmt(total), "label": label}


def top_transactions(n: int = 5, period: str = "all", category: str | None = None) -> dict[str, Any]:
    """Return the N largest transactions, optionally filtered."""
    df = _load()
    if df.empty:
        return {"error": "No transactions loaded."}

    today = date.today()

    if period == "this_month":
        mask = (df["date"].dt.year == today.year) & (df["date"].dt.month == today.month)
    elif period == "last_month":
        first_of_this = today.replace(day=1)
        last_month_end = first_of_this - pd.Timedelta(days=1)
        mask = (
            (df["date"].dt.year == last_month_end.year)
            & (df["date"].dt.month == last_month_end.month)
        )
    elif period != "all":
        try:
            dt = datetime.strptime(period, "%Y-%m")
            mask = (df["date"].dt.year == dt.year) & (df["date"].dt.month == dt.month)
        except ValueError:
            return {"error": f"Unknown period '{period}'."}
    else:
        mask = pd.Series([True] * len(df), index=df.index)

    subset = df[mask]
    if category:
        subset = subset[subset["category"].str.lower() == category.lower()]

    top = subset.nlargest(n, "amount")[["date", "description", "amount", "category"]]
    rows = [
        {
            "date": r["date"].strftime("%d %b %Y"),
            "description": r["description"],
            "amount": _fmt(r["amount"]),
            "category": r["category"],
        }
        for _, r in top.iterrows()
    ]
    return {"transactions": rows, "count": len(rows)}


def monthly_summary() -> dict[str, Any]:
    """Return a month-by-month spending summary across all data."""
    df = _load()
    if df.empty:
        return {"error": "No transactions loaded."}

    df["month"] = df["date"].dt.to_period("M")
    grouped = df.groupby("month")["amount"].agg(["sum", "count"])
    rows = [
        {
            "month": str(period),
            "total": _fmt(row["sum"]),
            "transactions": int(row["count"]),
        }
        for period, row in grouped.iterrows()
    ]
    return {"months": rows}


def average_daily_spending(period: str = "this_month") -> dict[str, Any]:
    """Return the average daily spend for a period."""
    df = _load()
    if df.empty:
        return {"error": "No transactions loaded."}

    today = date.today()

    if period == "this_month":
        mask = (df["date"].dt.year == today.year) & (df["date"].dt.month == today.month)
        # days elapsed so far this month
        days = today.day
        label = today.strftime("%B %Y")
    elif period == "last_month":
        first_of_this = today.replace(day=1)
        last_month_end = first_of_this - pd.Timedelta(days=1)
        mask = (
            (df["date"].dt.year == last_month_end.year)
            & (df["date"].dt.month == last_month_end.month)
        )
        days = calendar.monthrange(last_month_end.year, last_month_end.month)[1]
        label = last_month_end.strftime("%B %Y")
    else:
        mask = pd.Series([True] * len(df), index=df.index)
        date_range = df["date"].max() - df["date"].min()
        days = max(date_range.days, 1)
        label = "all time"

    subset = df[mask]
    if subset.empty:
        return {"average_daily": _fmt(0), "label": label, "days": days}

    total = subset["amount"].sum()
    return {
        "average_daily": _fmt(total / days),
        "total": _fmt(total),
        "days": days,
        "label": label,
    }


def search_transactions(keyword: str) -> dict[str, Any]:
    """Search transactions by keyword in description."""
    df = _load()
    if df.empty:
        return {"error": "No transactions loaded."}

    mask = df["description"].str.contains(keyword, case=False, na=False)
    results = df[mask].sort_values("date", ascending=False)
    rows = [
        {
            "date": r["date"].strftime("%d %b %Y"),
            "description": r["description"],
            "amount": _fmt(r["amount"]),
            "category": r["category"],
        }
        for _, r in results.iterrows()
    ]
    total = results["amount"].sum()
    return {
        "keyword": keyword,
        "matches": rows,
        "count": len(rows),
        "total": _fmt(total),
    }


# ---------------------------------------------------------------------------
# Tool registry (OpenAI-style function schemas)
# ---------------------------------------------------------------------------

TOOLS: list[dict[str, Any]] = [
    {
        "name": "total_spending",
        "description": (
            "Return total amount spent in a period, optionally filtered by category. "
            "Use this for questions like 'How much did I spend this month?' or "
            "'How much on food last month?'"
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "period": {
                    "type": "string",
                    "description": "One of: 'all', 'this_month', 'last_month', 'YYYY-MM'",
                    "default": "this_month",
                },
                "category": {
                    "type": "string",
                    "description": "Optional category filter: Food, Transportation, Entertainment, Education, Utilities, Other",
                },
            },
        },
    },
    {
        "name": "spending_by_category",
        "description": (
            "Break down spending by category with amounts and percentages. "
            "Use for 'What did I spend most on?' or 'Show my spending breakdown'."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "period": {
                    "type": "string",
                    "description": "One of: 'all', 'this_month', 'last_month', 'YYYY-MM'",
                    "default": "this_month",
                },
            },
        },
    },
    {
        "name": "top_transactions",
        "description": (
            "Return the N largest transactions, optionally filtered by period and category."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "n": {"type": "integer", "description": "Number of transactions to return", "default": 5},
                "period": {"type": "string", "default": "all"},
                "category": {"type": "string"},
            },
        },
    },
    {
        "name": "monthly_summary",
        "description": "Return a month-by-month spending summary across all uploaded data.",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "average_daily_spending",
        "description": "Return the average daily spend for a period.",
        "input_schema": {
            "type": "object",
            "properties": {
                "period": {
                    "type": "string",
                    "description": "One of: 'all', 'this_month', 'last_month'",
                    "default": "this_month",
                },
            },
        },
    },
    {
        "name": "search_transactions",
        "description": "Search transactions by keyword in description.",
        "input_schema": {
            "type": "object",
            "properties": {
                "keyword": {"type": "string", "description": "Search term"},
            },
            "required": ["keyword"],
        },
    },
]

# ---------------------------------------------------------------------------
# Dispatcher
# ---------------------------------------------------------------------------

_REGISTRY = {
    "total_spending": total_spending,
    "spending_by_category": spending_by_category,
    "top_transactions": top_transactions,
    "monthly_summary": monthly_summary,
    "average_daily_spending": average_daily_spending,
    "search_transactions": search_transactions,
}


def call_tool(name: str, arguments: dict[str, Any]) -> str:
    """
    Call the named tool with *arguments* and return its result as a JSON string.
    Raises ValueError for unknown tool names.
    """
    fn = _REGISTRY.get(name)
    if fn is None:
        raise ValueError(f"Unknown tool '{name}'. Available: {list(_REGISTRY)}")
    result = fn(**arguments)
    return json.dumps(result, ensure_ascii=False)
