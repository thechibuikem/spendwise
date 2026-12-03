"""
Anomaly detection for SpendWise.

Two documented rules are applied, in order:

RULE 1 — Z-score outlier (per-category)
    Within each category, flag any transaction whose amount is more than
    2.5 standard deviations above the category mean.  Requires at least 5
    transactions in the category; smaller groups use the global threshold.
    Rationale: surface single purchases that are unusually large relative
    to what the student normally spends in that area.

RULE 2 — Week-over-week spending jump
    Compare total spending in the current calendar week (Mon–Sun) to the
    average of the previous two full weeks.  Flag the week when the jump
    exceeds 50 %.
    Rationale: catch lifestyle shifts (e.g. a party week, a re-stocking
    binge) that inflate overall spend.

Both rules only fire when enough data exists to avoid false positives on
very sparse data sets.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

import pandas as pd

# ── tuneable thresholds ────────────────────────────────────────────────────
Z_THRESHOLD = 2.5          # standard deviations
MIN_GROUP_SIZE = 5         # minimum transactions to use per-category z-score
GLOBAL_MULTIPLIER = 3.0    # fallback: amount > GLOBAL_MULTIPLIER × category mean
WEEK_JUMP_RATIO = 0.50     # 50 % increase week-over-week triggers a flag


@dataclass
class AnomalyFlag:
    rule: Literal["z_score_outlier", "week_spending_jump"]
    description: str          # human-readable explanation with actual numbers
    transaction_ids: list[int] = field(default_factory=list)
    week_label: str | None = None   # e.g. "2024-W12" (for rule 2)


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def detect(df: pd.DataFrame) -> list[AnomalyFlag]:
    """
    Run both anomaly rules on *df* and return a list of AnomalyFlag objects.

    *df* must have columns: id, date (datetime64), description, amount, category.
    Returns an empty list when there is insufficient data.
    """
    flags: list[AnomalyFlag] = []
    if df.empty:
        return flags

    flags.extend(_rule_zscore(df))
    flags.extend(_rule_week_jump(df))
    return flags


# ---------------------------------------------------------------------------
# Rule 1 — Z-score outlier per category
# ---------------------------------------------------------------------------

def _rule_zscore(df: pd.DataFrame) -> list[AnomalyFlag]:
    flags: list[AnomalyFlag] = []

    for category, group in df.groupby("category"):
        mean = group["amount"].mean()
        std = group["amount"].std()

        if len(group) >= MIN_GROUP_SIZE and std > 0:
            # Proper z-score when enough samples exist
            outliers = group[
                (group["amount"] - mean) / std > Z_THRESHOLD
            ]
            threshold_label = (
                f"z-score > {Z_THRESHOLD} (mean ₦{mean:,.0f}, "
                f"std ₦{std:,.0f})"
            )
        else:
            # Fallback: simply > GLOBAL_MULTIPLIER × mean
            outliers = group[group["amount"] > GLOBAL_MULTIPLIER * mean]
            threshold_label = (
                f"> {GLOBAL_MULTIPLIER}× category mean (₦{mean:,.0f})"
            )

        for _, row in outliers.iterrows():
            flags.append(
                AnomalyFlag(
                    rule="z_score_outlier",
                    description=(
                        f"Unusually large {category} transaction: "
                        f"₦{row['amount']:,.0f} on {row['date'].strftime('%d %b %Y')} "
                        f"(\"{row['description']}\")  — {threshold_label}."
                    ),
                    transaction_ids=[int(row["id"])],
                )
            )

    return flags


# ---------------------------------------------------------------------------
# Rule 2 — Week-over-week spending jump
# ---------------------------------------------------------------------------

def _rule_week_jump(df: pd.DataFrame) -> list[AnomalyFlag]:
    flags: list[AnomalyFlag] = []

    weekly = (
        df.assign(week=df["date"].dt.to_period("W"))
        .groupby("week")["amount"]
        .sum()
        .sort_index()
    )

    if len(weekly) < 3:
        return flags   # need at least 3 weeks to compare

    weeks = weekly.index.tolist()
    for i in range(2, len(weeks)):
        current_week = weeks[i]
        prev_two_avg = (weekly[weeks[i - 1]] + weekly[weeks[i - 2]]) / 2
        current_total = weekly[current_week]

        if prev_two_avg > 0:
            ratio = (current_total - prev_two_avg) / prev_two_avg
            if ratio > WEEK_JUMP_RATIO:
                # Collect IDs of transactions in that week
                week_start = current_week.start_time.normalize()
                week_end = current_week.end_time.normalize()
                ids = df[
                    (df["date"] >= week_start) & (df["date"] <= week_end)
                ]["id"].tolist()
                flags.append(
                    AnomalyFlag(
                        rule="week_spending_jump",
                        description=(
                            f"Spending jumped {ratio * 100:.0f}% in week "
                            f"{current_week}: ₦{current_total:,.0f} vs "
                            f"prior-2-week average of ₦{prev_two_avg:,.0f}."
                        ),
                        transaction_ids=[int(i) for i in ids],
                        week_label=str(current_week),
                    )
                )

    return flags
