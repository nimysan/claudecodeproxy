#!/usr/bin/env python3
"""Minimal Strands harness probe for claudecodeproxy client-side tool use."""

from __future__ import annotations

import argparse
import json
import os
import sys

from strands import Agent, tool
from strands.models.anthropic import AnthropicModel

TOOL_CALLS = {"count": 0}


@tool
def add_numbers(left: int, right: int) -> int:
    """Add two integers and return the exact sum.

    Args:
        left: First integer.
        right: Second integer.
    """
    TOOL_CALLS["count"] += 1
    return left + right


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Check whether claudecodeproxy supports a Strands client tool loop."
    )
    parser.add_argument(
        "--base-url",
        default=os.getenv("CLAUDECODEPROXY_BASE_URL", "http://127.0.0.1:3456"),
    )
    parser.add_argument(
        "--model",
        default=os.getenv("CLAUDECODEPROXY_MODEL", "claude-sonnet-5-5"),
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    model = AnthropicModel(
        client_args={
            "api_key": "local-proxy-placeholder",
            "base_url": args.base_url,
            "timeout": 15.0,
            "max_retries": 0,
        },
        model_id=args.model,
        max_tokens=256,
    )
    agent = Agent(model=model, tools=[add_numbers], callback_handler=None)

    try:
        result = agent(
            "You must call the add_numbers tool with left=19 and right=23. "
            "After receiving the tool result, reply with only the number."
        )
    except Exception as error:  # noqa: BLE001 - this probe reports provider failures
        print(
            json.dumps(
                {
                    "status": "provider_error",
                    "model": args.model,
                    "base_url": args.base_url,
                    "tool_calls": TOOL_CALLS["count"],
                    "error_type": type(error).__name__,
                    "error": str(error),
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 2

    answer = str(result).strip()
    success = TOOL_CALLS["count"] > 0 and "42" in answer
    print(
        json.dumps(
            {
                "status": "success" if success else "tool_not_called",
                "model": args.model,
                "base_url": args.base_url,
                "tool_calls": TOOL_CALLS["count"],
                "answer": answer,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if success else 3


if __name__ == "__main__":
    sys.exit(main())
