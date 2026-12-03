"""
Amazon Bedrock implementation of AIProvider.

Uses Claude 3 Sonnet via the converse API, which supports native tool use.

Configuration
-------------
Set these environment variables (or pass to the constructor):
  AWS_DEFAULT_REGION   e.g. us-east-1
  AWS_ACCESS_KEY_ID
  AWS_SECRET_ACCESS_KEY

Or use an IAM role / AWS SSO profile — boto3 picks up the standard chain.
"""

from __future__ import annotations

import os
from typing import Any

import boto3

from spendwise.ai.provider import AIProvider, AIResponse

DEFAULT_MODEL = "anthropic.claude-3-sonnet-20240229-v1:0"
DEFAULT_REGION = "us-east-1"


class BedrockProvider(AIProvider):
    """
    Calls Claude via Bedrock's converse() API.

    converse() is the unified multi-model API that handles tool_use blocks
    natively, so we don't need to parse raw XML or JSON stop-sequences.
    """

    def __init__(
        self,
        model_id: str = DEFAULT_MODEL,
        region: str | None = None,
    ) -> None:
        self.model_id = model_id
        self.client = boto3.client(
            "bedrock-runtime",
            region_name=region or os.environ.get("AWS_DEFAULT_REGION", DEFAULT_REGION),
        )

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        system_prompt: str = "",
    ) -> AIResponse:
        """
        Send messages to Bedrock Claude and return an AIResponse.

        messages must follow the Bedrock converse format:
          {"role": "user"|"assistant", "content": [...blocks...]}
        """
        kwargs: dict[str, Any] = {
            "modelId": self.model_id,
            "messages": messages,
            "toolConfig": {
                "tools": [
                    {"toolSpec": {
                        "name": t["name"],
                        "description": t["description"],
                        "inputSchema": {"json": t["input_schema"]},
                    }}
                    for t in tools
                ]
            },
        }
        if system_prompt:
            kwargs["system"] = [{"text": system_prompt}]

        response = self.client.converse(**kwargs)
        output_message = response["output"]["message"]
        stop_reason = response["stopReason"]

        # Tool call?
        if stop_reason == "tool_use":
            for block in output_message["content"]:
                if block.get("type") == "toolUse" or "toolUse" in block:
                    tool_block = block.get("toolUse", block)
                    return AIResponse(
                        is_tool_call=True,
                        tool_name=tool_block["name"],
                        tool_args=tool_block["input"],
                        tool_use_id=tool_block["toolUseId"],
                        raw=response,
                    )

        # Text response
        text = ""
        for block in output_message["content"]:
            if block.get("type") == "text" or "text" in block:
                text += block.get("text", "")

        return AIResponse(is_tool_call=False, text=text, raw=response)
