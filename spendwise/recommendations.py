"""
Spending recommendations for SpendWise.

Generates at least three actionable recommendations, where every number
cited traces back to real transaction data or traceable calculations.

Recommendations are presented with their source data for transparency.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from spendwise.db import fetch_all


@dataclass
class Recommendation:
    title: str
    message: str
    savings: float | None = None      # Naira per month, if quantifiable
    source_data: dict | None = None   # dict showing the calculation


def generate() -> list[Recommendation]:
    """
    Analyze spending and return 3+ recommendations.
    Returns an empty list if there is no data.
    """
    df = fetch_all()
    if df.empty:
        return []

    recs: list[Recommendation] = []

    # R1: highest-spend category
    recs.append(_recommend_top_category(df))

    # R2: frequent small purchases that add up
    recs.append(_recommend_small_frequent(df))

    # R3: expensive single purchases
    recs.append(_recommend_large_one_offs(df))

    # R4: unused subscriptions / utilities (heuristic: if Utilities > 15 % of total)
    r = _recommend_utilities_check(df)
    if r:
        recs.append(r)

    return recs


# ---------------------------------------------------------------------------
# Individual recommendation rules
# ---------------------------------------------------------------------------

def _recommend_top_category(df: pd.DataFrame) -> Recommendation:
    """Identify the category consuming the most spending."""
    grouped = df.groupby("category")["amount"].sum().sort_values(ascending=False)
    top_cat = grouped.index[0]
    top_amt = grouped.iloc[0]
    total = df["amount"].sum()
    pct = top_amt / total * 100

    count = len(df[df["category"] == top_cat])

    return Recommendation(
        title=f"Your biggest spend is {top_cat}",
        message=(
            f"You've spent ₦{top_amt:,.0f} on {top_cat} ({pct:.1f}% of total), "
            f"across {count} transactions. Consider setting a monthly cap or "
            f"finding cheaper alternatives."
        ),
        savings=top_amt * 0.15,  # heuristic: aim to cut 15 %
        source_data={
            "category": top_cat,
            "total_spent": float(top_amt),
            "transactions": count,
            "percentage_of_total": round(pct, 1),
        },
    )


def _recommend_small_frequent(df: pd.DataFrame) -> Recommendation:
    """Identify frequent small purchases (<= ₦500) that add up."""
    threshold = 500
    small = df[df["amount"] <= threshold]
    count = len(small)
    total_small = small["amount"].sum()

    if count == 0:
        # fallback: no small transactions
        return Recommendation(
            title="No frequent small purchases detected",
            message="Good job! You're not leaking money on tiny impulse buys.",
            savings=0,
            source_data={"threshold": threshold, "count": 0, "total": 0},
        )

    per_week = total_small / max(1, (df["date"].max() - df["date"].min()).days / 7)
    per_month = per_week * 4.33  # average weeks per month

    return Recommendation(
        title=f"{count} small purchases add up",
        message=(
            f"You have {count} transactions of ₦{threshold} or less, totaling "
            f"₦{total_small:,.0f}. That's roughly ₦{per_month:,.0f}/month on small buys. "
            f"Cutting these in half could save ₦{per_month * 0.5:,.0f}/month."
        ),
        savings=per_month * 0.5,
        source_data={
            "threshold": threshold,
            "count": count,
            "total": float(total_small),
            "avg_per_month": round(per_month, 2),
        },
    )


def _recommend_large_one_offs(df: pd.DataFrame) -> Recommendation:
    """Flag the single largest purchase."""
    largest = df.nlargest(1, "amount").iloc[0]
    amt = largest["amount"]
    desc = largest["description"]
    cat = largest["category"]
    dt = largest["date"].strftime("%d %b %Y")

    return Recommendation(
        title="Your largest single purchase",
        message=(
            f"Your biggest transaction was ₦{amt:,.0f} on {dt} "
            f"({cat}: \"{desc}\"). Make sure one-off large expenses like this "
            f"are planned and necessary."
        ),
        savings=None,  # not recurring
        source_data={
            "amount": float(amt),
            "date": dt,
            "description": desc,
            "category": cat,
        },
    )


def _recommend_utilities_check(df: pd.DataFrame) -> Recommendation | None:
    """If utilities are > 15 % of spending, suggest an audit."""
    grouped = df.groupby("category")["amount"].sum()
    if "Utilities" not in grouped:
        return None

    util_amt = grouped["Utilities"]
    total = df["amount"].sum()
    pct = util_amt / total * 100

    if pct <= 15:
        return None

    count = len(df[df["category"] == "Utilities"])

    return Recommendation(
        title="Utilities are high",
        message=(
            f"Utilities account for ₦{util_amt:,.0f} ({pct:.1f}% of spending) "
            f"over {count} transactions. Review subscriptions, airtime, and internet "
            f"plans — there may be cheaper bundles or unused services."
        ),
        savings=util_amt * 0.20,  # heuristic: 20 % reduction is achievable
        source_data={
            "utilities_total": float(util_amt),
            "percentage_of_total": round(pct, 1),
            "transactions": count,
        },
    )
