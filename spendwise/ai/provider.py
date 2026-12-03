"""
AI provider interface.

All AI backends implement AIProvider.  The chat module imports this
interface and never talks to Bedrock or the mock directly, so they are
fully interchangeable.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class AIProvider(ABC):
    """
    Thin abstraction over an AI model that supports tool/function calling.

    The provider is responsible for:
    - Sending messages + tool schemas to the model
    - Parsing the response into either a text reply or a tool_call request
    - Nothing else — it does not call the tools itself
    """

    @abstractmethod
    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        system_prompt: str = "",
    ) -> "AIResponse":
        """
        Send *messages* to the model and return an AIResponse.

        messages: list of {"role": "user"|"assistant"|"tool", "content": ...}
        tools:    list of tool schemas (see tools.py TOOLS)
        """
        ...


class AIResponse:
    """
    Result from one round-trip to the AI.

    Exactly one of is_tool_call / is_text will be True.
    """

    def __init__(
        self,
        is_tool_call: bool,
        tool_name: str | None = None,
        tool_args: dict[str, Any] | None = None,
        tool_use_id: str | None = None,
        text: str | None = None,
        raw: Any = None,
    ) -> None:
        self.is_tool_call = is_tool_call
        self.is_text = not is_tool_call
        self.tool_name = tool_name
        self.tool_args = tool_args or {}
        self.tool_use_id = tool_use_id
        self.text = text
        self.raw = raw  # provider-specific raw response for debugging

    def __repr__(self) -> str:
        if self.is_tool_call:
            return f"<AIResponse tool_call={self.tool_name} args={self.tool_args}>"
        return f"<AIResponse text={self.text!r:.60}>"
