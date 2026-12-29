#!/usr/bin/env python3
"""Strands agent with 4 tools on claudecodeproxy, using the JSON-prompt workaround.

The proxy rejects the native `tools` field (HTTP 400). This custom Strands model
puts the tool list into the prompt, asks the model to answer with one JSON
object, and turns that JSON back into Strands tool-use events.
"""

from __future__ import annotations

import argparse
import ast
import json
import math
import os
import re
import urllib.request
import uuid
from datetime import datetime
from typing import Any, AsyncIterable

from strands import Agent, tool
from strands.models import Model

CALLS: list[str] = []


@tool
def get_weather(city: str) -> str:
    """Get the current weather of a city.

    Args:
        city: City name.
    """
    CALLS.append("get_weather")
    data = {"北京": "晴, -3°C", "上海": "多云, 8°C", "深圳": "小雨, 19°C"}
    return data.get(city, "未知城市")


@tool
def calculate(expression: str) -> str:
    """Evaluate a math expression such as '12*(3+4)' or 'sqrt(81)'.

    Args:
        expression: Arithmetic expression.
    """
    CALLS.append("calculate")
    allowed = {"sqrt": math.sqrt, "pow": pow, "abs": abs}

    def ev(node: ast.AST) -> float:
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.BinOp):
            l, r = ev(node.left), ev(node.right)
            if isinstance(node.op, ast.Add):
                return l + r
            if isinstance(node.op, ast.Sub):
                return l - r
            if isinstance(node.op, ast.Mult):
                return l * r
            if isinstance(node.op, ast.Div):
                return l / r
            if isinstance(node.op, ast.Pow):
                return l**r
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -ev(node.operand)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in allowed:
            return allowed[node.func.id](*[ev(a) for a in node.args])
        raise ValueError("unsupported expression")

    return str(ev(ast.parse(expression, mode="eval").body))


@tool
def get_time() -> str:
    """Get the current local date and time."""
    CALLS.append("get_time")
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


@tool
def word_count(text: str) -> str:
    """Count characters and words in a text.

    Args:
        text: Text to count.
    """
    CALLS.append("word_count")
    return json.dumps({"chars": len(text), "words": len(text.split())})


def _text_of(block: dict[str, Any]) -> str:
    if "text" in block:
        return block["text"]
    if "toolUse" in block:
        t = block["toolUse"]
        return json.dumps({"tool": t["name"], "args": t["input"]}, ensure_ascii=False)
    if "toolResult" in block:
        parts = []
        for c in block["toolResult"]["content"]:
            parts.append(c["text"] if "text" in c else json.dumps(c.get("json"), ensure_ascii=False))
        return "TOOL_RESULT: " + " ".join(parts)
    return ""


class JsonToolModel(Model):
    """Strands model that fakes tool use through JSON prompts."""

    def __init__(self, base_url: str, model_id: str, max_tokens: int = 512) -> None:
        self.config = {"model_id": model_id, "max_tokens": max_tokens}
        self.base_url = base_url.rstrip("/")

    def update_config(self, **model_config: Any) -> None:
        self.config.update(model_config)

    def get_config(self) -> Any:
        return self.config

    async def structured_output(self, output_model, prompt, system_prompt=None, **kwargs):  # noqa: ANN001
        raise NotImplementedError("structured_output is not supported")
        yield {}  # pragma: no cover

    def _system(self, system_prompt: str | None, tool_specs: list[dict[str, Any]] | None) -> str:
        lines = [system_prompt or ""]
        if tool_specs:
            lines.append("Available tools:")
            for s in tool_specs:
                schema = s["inputSchema"]["json"]
                lines.append(f"- {s['name']}: {s.get('description', '')} args schema: {json.dumps(schema.get('properties', {}))}")
            lines.append(
                'To use a tool, reply with ONLY one JSON object: {"tool":"<name>","args":{...}}. '
                "No other text. Call one tool at a time. After a TOOL_RESULT message, "
                "call another tool if needed, otherwise answer the user in plain text."
            )
        return "\n".join(lines)

    def _call(self, system: str, messages: list[dict[str, Any]]) -> str:
        body = {
            "model": self.config["model_id"],
            "max_tokens": self.config["max_tokens"],
            "system": system,
            "messages": messages,
        }
        req = urllib.request.Request(
            f"{self.base_url}/v1/messages",
            data=json.dumps(body).encode(),
            headers={"content-type": "application/json", "x-api-key": "x", "anthropic-version": "2023-06-01"},
        )
        with urllib.request.urlopen(req, timeout=120) as r:  # noqa: S310
            data = json.load(r)
        return "".join(b.get("text", "") for b in data["content"])

    async def stream(self, messages, tool_specs=None, system_prompt=None, **kwargs) -> AsyncIterable[dict[str, Any]]:  # noqa: ANN001
        api_messages: list[dict[str, Any]] = []
        for m in messages:
            text = "\n".join(_text_of(b) for b in m["content"]).strip()
            if text:
                api_messages.append({"role": m["role"], "content": text})
        reply = self._call(self._system(system_prompt, tool_specs), api_messages).strip()

        call = None
        match = re.search(r"\{.*\}", reply, re.S)
        if tool_specs and match:
            try:
                obj = json.loads(match.group(0))
                if isinstance(obj, dict) and obj.get("tool") in {s["name"] for s in tool_specs}:
                    call = obj
            except json.JSONDecodeError:
                pass

        yield {"messageStart": {"role": "assistant"}}
        if call:
            yield {"contentBlockStart": {"start": {"toolUse": {"toolUseId": f"tu_{uuid.uuid4().hex[:8]}", "name": call["tool"]}}}}
            yield {"contentBlockDelta": {"delta": {"toolUse": {"input": json.dumps(call.get("args") or {})}}}}
            yield {"contentBlockStop": {}}
            yield {"messageStop": {"stopReason": "tool_use"}}
        else:
            yield {"contentBlockDelta": {"delta": {"text": reply}}}
            yield {"contentBlockStop": {}}
            yield {"messageStop": {"stopReason": "end_turn"}}


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--base-url", default=os.getenv("CLAUDECODEPROXY_BASE_URL", "http://127.0.0.1:3456"))
    p.add_argument("--model", default=os.getenv("CLAUDECODEPROXY_MODEL", "claude-haiku-5-5"))
    p.add_argument("prompt", nargs="?", default="现在几点？再查一下北京和上海的天气，并算出两地温度之和。")
    args = p.parse_args()

    agent = Agent(
        model=JsonToolModel(args.base_url, args.model),
        tools=[get_weather, calculate, get_time, word_count],
        system_prompt="你是一个中文助手，需要时调用工具，最后用中文简短回答。",
        callback_handler=None,
    )
    result = agent(args.prompt)
    print(json.dumps({"tool_calls": CALLS, "answer": str(result).strip()}, ensure_ascii=False, indent=2))
    return 0 if CALLS else 1


if __name__ == "__main__":
    raise SystemExit(main())
