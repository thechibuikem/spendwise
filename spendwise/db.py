"""
SQLite persistence layer.

Schema
------
transactions:
    id          INTEGER PRIMARY KEY
    date        TEXT    (ISO-8601)
    description TEXT
    amount      REAL    (Naira, positive = expense)
    category    TEXT

All reads return Pydantic models; all writes accept them.
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Generator, Optional

import pandas as pd
from pydantic import BaseModel, Field, field_validator

DB_PATH = Path("spendwise.db")

VALID_CATEGORIES = {
    "Food",
    "Transportation",
    "Entertainment",
    "Education",
    "Utilities",
    "Other",
}


# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------


class Transaction(BaseModel):
    id: Optional[int] = None
    date: str  # ISO-8601, e.g. "2024-03-15"
    description: str
    amount: float = Field(..., gt=0, description="Expense amount in Naira (positive)")
    category: str = "Other"

    @field_validator("category")
    @classmethod
    def category_must_be_valid(cls, v: str) -> str:
        if v not in VALID_CATEGORIES:
            raise ValueError(
                f"Category '{v}' is not one of {sorted(VALID_CATEGORIES)}"
            )
        return v

    @field_validator("date")
    @classmethod
    def date_must_be_iso(cls, v: str) -> str:
        # Accept anything pandas can parse; store as ISO date string.
        try:
            parsed = pd.to_datetime(v)
            return parsed.strftime("%Y-%m-%d")
        except Exception:
            raise ValueError(f"Cannot parse date '{v}'. Expected YYYY-MM-DD.")


# ---------------------------------------------------------------------------
# Connection helper
# ---------------------------------------------------------------------------


@contextmanager
def _connect() -> Generator[sqlite3.Connection, None, None]:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# DDL
# ---------------------------------------------------------------------------


def init_db() -> None:
    with _connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS transactions (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                date        TEXT    NOT NULL,
                description TEXT    NOT NULL,
                amount      REAL    NOT NULL,
                category    TEXT    NOT NULL DEFAULT 'Other'
            )
            """
        )


# ---------------------------------------------------------------------------
# Write helpers
# ---------------------------------------------------------------------------


def insert_transactions(rows: list[Transaction]) -> None:
    with _connect() as conn:
        conn.executemany(
            "INSERT INTO transactions (date, description, amount, category) "
            "VALUES (:date, :description, :amount, :category)",
            [r.model_dump(exclude={"id"}) for r in rows],
        )


def clear_transactions() -> None:
    with _connect() as conn:
        conn.execute("DELETE FROM transactions")


def update_category(transaction_id: int, category: str) -> None:
    if category not in VALID_CATEGORIES:
        raise ValueError(f"'{category}' is not a valid category.")
    with _connect() as conn:
        conn.execute(
            "UPDATE transactions SET category = ? WHERE id = ?",
            (category, transaction_id),
        )


# ---------------------------------------------------------------------------
# Read helpers
# ---------------------------------------------------------------------------


def fetch_all() -> pd.DataFrame:
    with _connect() as conn:
        df = pd.read_sql_query(
            "SELECT * FROM transactions ORDER BY date, id", conn
        )
    if not df.empty:
        df["date"] = pd.to_datetime(df["date"])
    return df


def has_transactions() -> bool:
    with _connect() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS n FROM transactions"
        ).fetchone()
    return row["n"] > 0
