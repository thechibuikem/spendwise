"""
Chat orchestration — the tool-call loop.

Flow
----
1. Add the user message to the conversation history.
2. Send history + tool schemas to the AI provider.
3. If the provider returns a tool call:
   a. Run the tool.
   b. Append tool_use + tool_result blocks to history.
   c. Go to step 2 (the model may chain multiple tool calls).
4. When the provider returns a text response, return it.

The loop is capped at MAX_TOOL_ROUNDS to prevent runaway recursion.
"""

from __future__ import annotations

from typing import Any

from spendwise.ai.provider import AIProvider
from spendwise.tools import TOOLS, call_tool

MAX_TOOL_ROUNDS = 6

SYSTEM_PROMPT = """\
You are SpendWise, an AI expense assistant for Nigerian university students.
Currency is Naira (₦).

RULES — follow them exactly:
1. Never invent or estimate spending numbers. Always call a tool to get real data.
2. When a user asks a financial question, call the most relevant tool first.
3. After receiving tool results, write a clear, friendly, concise answer.
4. Format amounts as ₦X,XXX.XX (e.g. ₦12,500.00).
5. If the user asks something that requires no data (e.g. "what can you do?"), answer directly.
6. Keep answers short — the user is reading on a small screen.
"""


def run_chat(
    user_message: str,
    history: list[dict[str, Any]],
    provider: AIProvider,
) -> tuple[str, list[dict[str, Any]]]:
    """
    Process one user turn and return (assistant_reply, updated_history).

    history is the full conversation so far in Bedrock converse format.
    It is mutated in place and also returned for convenience.
    """
    # Append user turn
    history.append({
        "role": "user",
        "content": [{"type": "text", "text": user_message}],
    })

    for round_no in range(MAX_TOOL_ROUNDS):
        response = provider.chat(
            messages=history,
            tools=TOOLS,
            system_prompt=SYSTEM_PROMPT,
        )

        if response.is_text:
            # Final answer — append and return
            history.append({
                "role": "assistant",
                "content": [{"type": "text", "text": response.text}],
            })
            return response.text, history

        # ── tool call ────────────────────────────────────────────────────
        tool_name = response.tool_name
        tool_args = response.tool_args
        tool_use_id = response.tool_use_id or f"tool_use_{round_no}"

        # Append the assistant's tool_use block to history
        history.append({
            "role": "assistant",
            "content": [{
                "type": "toolUse",
                "toolUse": {
                    "toolUseId": tool_use_id,
                    "name": tool_name,
                    "input": tool_args,
                },
            }],
        })

        # Execute the tool
        try:
            tool_result = call_tool(tool_name, tool_args)
        except Exception as exc:
            tool_result = f'{{"error": "{exc}"}}'

        # Append tool result so the model can read it next round
        history.append({
            "role": "user",
            "content": [{
                "type": "toolResult",
                "toolResult": {
                    "toolUseId": tool_use_id,
                    "content": [{"type": "text", "text": tool_result}],
                },
            }],
        })

    # Safety fallback: loop exhausted without a text response
    fallback = "I wasn't able to complete that query — please try rephrasing."
    history.append({
        "role": "assistant",
        "content": [{"type": "text", "text": fallback}],
    })
    return fallback, history
