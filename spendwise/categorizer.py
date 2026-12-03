"""
Keyword-rule categorizer.

Rules
-----
Each category owns a list of lowercase keyword fragments.  A description
matches a category when any fragment appears as a whole word or substring
(case-insensitive).  Categories are tested in priority order; the first
match wins.  Unmatched descriptions fall back to "Other".

Priority order (highest first):
  Education → Transportation → Utilities → Food → Entertainment → Other
"""

from __future__ import annotations

import re
from typing import Sequence

# ---------------------------------------------------------------------------
# Keyword table
# ---------------------------------------------------------------------------

RULES: dict[str, list[str]] = {
    "Education": [
        "school fees",
        "tuition",
        "textbook",
        "book",
        "library",
        "course",
        "exam",
        "lecture",
        "study",
        "stationery",
        "pen",
        "notebook",
        "hostel",
        "university",
        "college",
        "academic",
        "assignment",
        "project",
        "data sub",          # data for academic use (heuristic)
    ],
    "Transportation": [
        "bus",
        "taxi",
        "uber",
        "bolt",
        "okada",
        "keke",
        "tricycle",
        "transport",
        "fare",
        "fuel",
        "petrol",
        "ride",
        "train",
        "flight",
        "park",
        "motor",
    ],
    "Utilities": [
        "electricity",
        "nepa",
        "phcn",
        "light bill",
        "water",
        "internet",
        "wifi",
        "airtime",
        "data",
        "mtn",
        "airtel",
        "glo",
        "9mobile",
        "subscription",
        "dstv",
        "startimes",
        "gotv",
        "cable",
        "generator",
        "diesel",
        "recharge",
        "top.?up",           # regex fragment: "top-up" / "topup"
    ],
    "Food": [
        "food",
        "lunch",
        "dinner",
        "breakfast",
        "meal",
        "rice",
        "beans",
        "bread",
        "suya",
        "amala",
        "eba",
        "pounded yam",
        "indomie",
        "noodle",
        "snack",
        "biscuit",
        "drinks",
        "water sachet",
        "pure water",
        "restaurant",
        "canteen",
        "bukateria",
        "eatery",
        "cafe",
        "shawarma",
        "chicken",
        "pizza",
        "grocery",
        "market",
        "supermarket",
        "shoprite",
        "spar",
    ],
    "Entertainment": [
        "movie",
        "cinema",
        "netflix",
        "spotify",
        "game",
        "gaming",
        "concert",
        "party",
        "bar",
        "club",
        "outing",
        "hangout",
        "fun",
        "event",
        "show",
        "ticket",
        "sport",
        "gym",
        "bowling",
    ],
}

# Pre-compile patterns: each keyword fragment becomes a regex that matches
# the fragment anywhere in the description string (not word-boundary limited
# because Nigerian slang can be run together, e.g. "busfare").
_COMPILED: list[tuple[str, list[re.Pattern[str]]]] = [
    (
        category,
        [re.compile(kw, re.IGNORECASE) for kw in keywords],
    )
    for category, keywords in RULES.items()
]


def categorize(description: str) -> str:
    """Return the best-matching category for *description*."""
    for category, patterns in _COMPILED:
        for pattern in patterns:
            if pattern.search(description):
                return category
    return "Other"


def categorize_many(descriptions: Sequence[str]) -> list[str]:
    """Vectorized categorize over a list of descriptions."""
    return [categorize(d) for d in descriptions]
