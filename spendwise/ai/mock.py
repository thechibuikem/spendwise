"""
Mock AI provider for testing.

Behaviour
---------
The mock inspects the user's last message and deterministically picks a
tool call or a text reply — no network required.

Rules (checked in order):
1. If the message contains a question word AND a spending keyword,
   call the most relevant tool.
2. If no tool fits, return a canned text reply.

This is enough for unit tests and offline demos.
"""

from __future__ import annotations

import re
from typing import Any

from spendwise.ai.provider import AIProvider, AIResponse


class MockProvider(AIProvider):
    """
    Deterministic mock that routes common questions to tool calls.
    """

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        system_prompt: str = "",
    ) -> AIResponse:
        # Extract the latest user text
        user_text = ""
        for m in reversed(messages):
            if m.get("role") == "user":
                content = m.get("content", "")
                if isinstance(content, str):
                    user_text = content
                elif isinstance(content, list):
                    for block in content:
                        if isinstance(block, dict) and block.get("type") == "text":
                            user_text += block.get("text", "")
                break

        lower = user_text.lower()

        # ── route to a tool ───────────────────────────────────────────────

        # "how much did I spend this month / last month / in March"
        if re.search(r"how much|total|spend|spent", lower):
            if "last month" in lower:
                return AIResponse(
                    is_tool_call=True,
                    tool_name="total_spending",
                    tool_args={"period": "last_month"},
                    tool_use_id="mock-001",
                )
            if re.search(r"\d{4}-\d{2}", lower):
                m = re.search(r"(\d{4}-\d{2})", lower)
                return AIResponse(
                    is_tool_call=True,
                    tool_name="total_spending",
                    tool_args={"period": m.group(1)},
                    tool_use_id="mock-002",
                )
            # default: this month
            return AIResponse(
                is_tool_call=True,
                tool_name="total_spending",
                tool_args={"period": "this_month"},
                tool_use_id="mock-003",
            )

        if re.search(r"breakdown|categor|most on|by categor", lower):
            period = "last_month" if "last month" in lower else "this_month"
            return AIResponse(
                is_tool_call=True,
                tool_name="spending_by_category",
                tool_args={"period": period},
                tool_use_id="mock-004",
            )

        if re.search(r"top|biggest|largest|expensive", lower):
            return AIResponse(
                is_tool_call=True,
                tool_name="top_transactions",
                tool_args={"n": 5, "period": "all"},
                tool_use_id="mock-005",
            )

        if re.search(r"daily|per day|average", lower):
            return AIResponse(
                is_tool_call=True,
                tool_name="average_daily_spending",
                tool_args={"period": "this_month"},
                tool_use_id="mock-006",
            )

        if re.search(r"monthly|month.by.month|summary", lower):
            return AIResponse(
                is_tool_call=True,
                tool_name="monthly_summary",
                tool_args={},
                tool_use_id="mock-007",
            )

        if re.search(r"search|find|look.?up", lower):
            # extract a rough keyword
            kw_match = re.search(r"(?:search|find|look.?up)\s+(?:for\s+)?(.+)", lower)
            keyword = kw_match.group(1).strip() if kw_match else "food"
            return AIResponse(
                is_tool_call=True,
                tool_name="search_transactions",
                tool_args={"keyword": keyword},
                tool_use_id="mock-008",
            )

        # ── fallback text reply ───────────────────────────────────────────
        return AIResponse(
            is_tool_call=False,
            text=(
                "I can help you understand your spending! Try asking:\n"
                "- \"How much did I spend this month?\"\n"
                "- \"Show my spending breakdown\"\n"
                "- \"What are my top 5 transactions?\"\n"
                "- \"What's my average daily spend?\"\n"
                "- \"Search for transport expenses\""
            ),
        )
