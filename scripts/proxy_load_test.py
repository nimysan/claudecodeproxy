#!/usr/bin/env python3
"""Load-test claudecodeproxy with text and multimodal workloads."""

from __future__ import annotations

import argparse
import base64
import csv
import json
import math
import random
import statistics
import sys
import time
import urllib.error
import urllib.request
import uuid
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_IMAGE = ROOT / "internal/server/testdata/cat.png"
DEFAULT_RESULTS_ROOT = ROOT / "doc/load-test-results"
CASE_NAMES = ("simple", "medium", "complex", "multimodal")
DEFAULT_MODELS = (
    "claude-haiku-5-5",
    "claude-sonnet-5-5",
    "claude-opus-5-5",
)

# USD per million tokens. Cache creation is reported as one total by Claude CLI,
# so the benchmark calculates a 5-minute lower bound and a 1-hour upper bound.
MODEL_PRICING = {
    "claude-haiku-5-5": {
        "input": 0.10,
        "output": 0.50,
        "cache_write_5m": 0.125,
        "cache_write_1h": 0.20,
        "cache_read": 0.01,
    },
    "claude-sonnet-5-5": {
        "input": 2.00,
        "output": 10.00,
        "cache_write_5m": 2.50,
        "cache_write_1h": 4.00,
        "cache_read": 0.10,
    },
    "claude-opus-5-5": {
        "input": 4.00,
        "output": 20.00,
        "cache_write_5m": 5.00,
        "cache_write_1h": 8.00,
        "cache_read": 0.20,
    },
}


@dataclass(frozen=True)
class WorkItem:
    sequence: int
    case: str
    model: str
    request_id: str


@dataclass
class Result:
    sequence: int
    case: str
    request_id: str
    started_at: str
    latency_ms: float
    http_status: int
    ok: bool
    requested_model: str
    response_model: str
    stop_reason: str
    input_tokens: int
    output_tokens: int
    cache_creation_input_tokens: int
    cache_read_input_tokens: int
    api_cost_min_usd: float
    api_cost_max_usd: float
    response_chars: int
    over_char_limit: bool
    error: str
    response_preview: str


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Benchmark claudecodeproxy across simple, medium, complex, and image workloads."
    )
    parser.add_argument("--endpoint", default="http://127.0.0.1:3456/v1/messages")
    parser.add_argument("--health-endpoint", default="http://127.0.0.1:3456/health")
    parser.add_argument(
        "--models",
        nargs="+",
        default=list(DEFAULT_MODELS),
        help="Exact proxy model IDs to test",
    )
    parser.add_argument("--iterations", type=int, default=100, help="Requests per model and case")
    parser.add_argument("--concurrency", type=int, default=4)
    parser.add_argument("--timeout", type=float, default=300.0, help="Per-request timeout in seconds")
    parser.add_argument("--max-response-chars", type=int, default=10_000)
    parser.add_argument("--image", type=Path, default=DEFAULT_IMAGE)
    parser.add_argument(
        "--cases",
        nargs="+",
        choices=CASE_NAMES,
        default=list(CASE_NAMES),
    )
    parser.add_argument("--seed", type=int, default=20261217)
    parser.add_argument("--progress-every", type=int, default=10)
    parser.add_argument(
        "--output-dir",
        type=Path,
        help="Result directory; defaults to doc/load-test-results/<UTC timestamp>",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the test plan without sending requests or writing result files",
    )
    args = parser.parse_args()

    if args.iterations < 1:
        parser.error("--iterations must be at least 1")
    if args.concurrency < 1:
        parser.error("--concurrency must be at least 1")
    if args.timeout <= 0:
        parser.error("--timeout must be positive")
    if args.max_response_chars < 1:
        parser.error("--max-response-chars must be at least 1")
    if "multimodal" in args.cases and not args.image.is_file():
        parser.error(f"image fixture not found: {args.image}")
    return args


def prompt_for(case: str, request_id: str) -> str:
    common = (
        f"测试编号：{request_id}。不要复述测试编号。"
        "只回答任务本身，不调用外部工具，不读取本地文件。"
    )
    if case == "simple":
        return (
            common
            + "请用中文回答：37 乘以 19 等于多少，并用一句不超过 30 个汉字的话说明计算结果。"
            "整个回答不得超过 100 个字符。"
        )
    if case == "medium":
        return (
            common
            + "请用 5 个编号要点解释大模型推理中 KV Cache 的作用、主要内存开销和两种优化方法。"
            "要求准确、结构清楚，全文 400 至 800 个中文字符，最多 1000 个字符。"
        )
    if case == "complex":
        return (
            common
            + "请为一家准备部署企业级大模型推理平台的公司撰写技术决策分析。"
            "比较自建 GPU 集群、云端 GPU 和托管推理 API，覆盖性能、成本、扩缩容、数据安全、"
            "运维复杂度、供应风险和适用场景；给出决策矩阵、分阶段落地计划和明确建议。"
            "使用 Markdown 标题和表格，全文 2000 至 4000 个中文字符，绝对不得超过 9500 个字符。"
        )
    if case == "multimodal":
        return (
            common
            + "请观察所附图片，识别主要主体，并从主体、颜色、构图和画面质量四方面给出简短分析。"
            "全文 300 至 600 个中文字符，最多 800 个字符。"
        )
    raise ValueError(f"unknown case: {case}")


def build_payload(
    item: WorkItem,
    image_b64: str | None,
) -> dict[str, Any]:
    prompt = prompt_for(item.case, item.request_id)
    if item.case == "multimodal":
        content: Any = [
            {"type": "text", "text": prompt},
            {
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": "image/png",
                    "data": image_b64,
                },
            },
        ]
    else:
        content = prompt

    max_tokens = {
        "simple": 128,
        "medium": 1024,
        "complex": 6144,
        "multimodal": 1024,
    }[item.case]
    return {
        "model": item.model,
        "max_tokens": max_tokens,
        "messages": [{"role": "user", "content": content}],
    }


def extract_text(body: dict[str, Any]) -> str:
    blocks = body.get("content") or []
    return "".join(
        block.get("text", "")
        for block in blocks
        if isinstance(block, dict) and block.get("type") == "text"
    )


def send_request(
    item: WorkItem,
    endpoint: str,
    image_b64: str | None,
    timeout: float,
    max_response_chars: int,
) -> Result:
    payload = build_payload(item, image_b64)
    request = urllib.request.Request(
        endpoint,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    started_at = datetime.now(timezone.utc).isoformat()
    start = time.perf_counter()
    status = 0
    body: dict[str, Any] = {}
    error = ""

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status = response.status
            raw = response.read()
            body = json.loads(raw)
    except urllib.error.HTTPError as exc:
        status = exc.code
        raw = exc.read()
        try:
            body = json.loads(raw)
            error = json.dumps(body.get("error", body), ensure_ascii=False)
        except json.JSONDecodeError:
            error = raw.decode("utf-8", errors="replace")[:1000]
    except Exception as exc:  # noqa: BLE001 - benchmark must record every failure
        error = f"{type(exc).__name__}: {exc}"

    latency_ms = (time.perf_counter() - start) * 1000
    text = extract_text(body)
    usage = body.get("usage") or {}
    input_tokens = int(usage.get("input_tokens") or 0)
    output_tokens = int(usage.get("output_tokens") or 0)
    cache_creation_tokens = int(usage.get("cache_creation_input_tokens") or 0)
    cache_read_tokens = int(usage.get("cache_read_input_tokens") or 0)
    pricing = MODEL_PRICING.get(item.model)
    if pricing:
        api_cost_min = (
            input_tokens * pricing["input"]
            + output_tokens * pricing["output"]
            + cache_creation_tokens * pricing["cache_write_5m"]
            + cache_read_tokens * pricing["cache_read"]
        ) / 1_000_000
        api_cost_max = (
            input_tokens * pricing["input"]
            + output_tokens * pricing["output"]
            + cache_creation_tokens * pricing["cache_write_1h"]
            + cache_read_tokens * pricing["cache_read"]
        ) / 1_000_000
    else:
        api_cost_min = 0.0
        api_cost_max = 0.0
    over_limit = len(text) > max_response_chars
    if over_limit and not error:
        error = f"response exceeded {max_response_chars} characters"

    return Result(
        sequence=item.sequence,
        case=item.case,
        request_id=item.request_id,
        started_at=started_at,
        latency_ms=round(latency_ms, 3),
        http_status=status,
        ok=status == 200 and not error and bool(text) and not over_limit,
        requested_model=item.model,
        response_model=str(body.get("model", "")),
        stop_reason=str(body.get("stop_reason", "")),
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cache_creation_input_tokens=cache_creation_tokens,
        cache_read_input_tokens=cache_read_tokens,
        api_cost_min_usd=round(api_cost_min, 8),
        api_cost_max_usd=round(api_cost_max, 8),
        response_chars=len(text),
        over_char_limit=over_limit,
        error=error,
        response_preview=text[:200].replace("\n", "\\n"),
    )


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    position = (len(ordered) - 1) * p
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    weight = position - lower
    return ordered[lower] * (1 - weight) + ordered[upper] * weight


def summarize_group(results: list[Result], wall_seconds: float) -> dict[str, Any]:
    latencies = [result.latency_ms for result in results]
    successes = [result for result in results if result.ok]
    return {
        "requests": len(results),
        "successful": len(successes),
        "failed": len(results) - len(successes),
        "success_rate": round(len(successes) / len(results), 6) if results else 0.0,
        "wall_seconds": round(wall_seconds, 3),
        "throughput_rps": round(len(results) / wall_seconds, 4) if wall_seconds else 0.0,
        "latency_ms": {
            "min": round(min(latencies), 3) if latencies else 0.0,
            "mean": round(statistics.fmean(latencies), 3) if latencies else 0.0,
            "p50": round(percentile(latencies, 0.50), 3),
            "p90": round(percentile(latencies, 0.90), 3),
            "p95": round(percentile(latencies, 0.95), 3),
            "p99": round(percentile(latencies, 0.99), 3),
            "max": round(max(latencies), 3) if latencies else 0.0,
        },
        "tokens": {
            "input_total": sum(result.input_tokens for result in results),
            "input_mean": round(statistics.fmean(result.input_tokens for result in results), 3)
            if results
            else 0.0,
            "output_total": sum(result.output_tokens for result in results),
            "output_mean": round(statistics.fmean(result.output_tokens for result in results), 3)
            if results
            else 0.0,
            "cache_creation_total": sum(result.cache_creation_input_tokens for result in results),
            "cache_read_total": sum(result.cache_read_input_tokens for result in results),
        },
        "api_equivalent_cost_usd": {
            "min_5m_cache": round(sum(result.api_cost_min_usd for result in results), 6),
            "max_1h_cache": round(sum(result.api_cost_max_usd for result in results), 6),
        },
        "response_chars": {
            "mean": round(statistics.fmean(result.response_chars for result in results), 3)
            if results
            else 0.0,
            "max": max((result.response_chars for result in results), default=0),
            "over_limit": sum(result.over_char_limit for result in results),
        },
        "http_statuses": dict(sorted(Counter(result.http_status for result in results).items())),
        "errors": dict(sorted(Counter(result.error for result in results if result.error).items())),
    }


def make_summary(
    results: list[Result],
    args: argparse.Namespace,
    wall_seconds: float,
) -> dict[str, Any]:
    by_model: dict[str, Any] = {}
    by_case: dict[str, Any] = {}
    by_model_case: dict[str, Any] = {}

    for model in args.models:
        model_results = [result for result in results if result.requested_model == model]
        by_model[model] = summarize_group(model_results, wall_seconds)
        for case in args.cases:
            key = f"{model}::{case}"
            group = [
                result
                for result in model_results
                if result.case == case
            ]
            by_model_case[key] = summarize_group(group, wall_seconds)

    for case in args.cases:
        case_results = [result for result in results if result.case == case]
        by_case[case] = summarize_group(case_results, wall_seconds)

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "endpoint": args.endpoint,
        "models": args.models,
        "iterations_per_model_case": args.iterations,
        "cases": args.cases,
        "concurrency": args.concurrency,
        "timeout_seconds": args.timeout,
        "max_response_chars": args.max_response_chars,
        "wall_seconds": round(wall_seconds, 3),
        "overall": summarize_group(results, wall_seconds),
        "by_model": by_model,
        "by_case": by_case,
        "by_model_case": by_model_case,
    }


def write_csv(path: Path, results: list[Result]) -> None:
    fieldnames = list(asdict(results[0]).keys()) if results else list(Result.__annotations__)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for result in sorted(results, key=lambda item: item.sequence):
            writer.writerow(asdict(result))


def write_markdown(path: Path, summary: dict[str, Any]) -> None:
    lines = [
        "# claudecodeproxy 压力测试报告",
        "",
        f"- 模型：{', '.join(f'`{model}`' for model in summary['models'])}",
        f"- 并发：{summary['concurrency']}",
        f"- 每个模型/任务组合请求数：{summary['iterations_per_model_case']}",
        f"- 总耗时：{summary['wall_seconds']} 秒",
        f"- API 等价费用：${summary['overall']['api_equivalent_cost_usd']['min_5m_cache']:.4f}–${summary['overall']['api_equivalent_cost_usd']['max_1h_cache']:.4f}",
        "",
        "| 模型 | 类型 | 请求 | 成功率 | 平均延迟(ms) | P50 | P95 | P99 | 输入 Token | 输出 Token | 缓存写入 | 缓存读取 | API 等价费用 | 平均字符数 |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for key, data in summary["by_model_case"].items():
        model, case = key.split("::", 1)
        latency = data["latency_ms"]
        tokens = data["tokens"]
        costs = data["api_equivalent_cost_usd"]
        chars = data["response_chars"]
        lines.append(
            f"| {model} | {case} | {data['requests']} | {data['success_rate']:.2%} | "
            f"{latency['mean']:.1f} | {latency['p50']:.1f} | {latency['p95']:.1f} | "
            f"{latency['p99']:.1f} | {tokens['input_total']} | {tokens['output_total']} | "
            f"{tokens['cache_creation_total']} | {tokens['cache_read_total']} | "
            f"${costs['min_5m_cache']:.4f}–${costs['max_1h_cache']:.4f} | {chars['mean']:.1f} |"
        )
    lines.extend(["", "## 错误", ""])
    errors_found = False
    for key, data in summary["by_model_case"].items():
        if data["errors"]:
            errors_found = True
            model, case = key.split("::", 1)
            lines.append(f"### {model} / {case}")
            for error, count in data["errors"].items():
                lines.append(f"- {count} × `{error}`")
    if not errors_found:
        lines.append("无。")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def check_health(url: str, timeout: float) -> None:
    try:
        with urllib.request.urlopen(url, timeout=min(timeout, 10.0)) as response:
            body = json.loads(response.read())
            if response.status != 200 or body.get("status") != "ok":
                raise RuntimeError(f"unexpected health response: HTTP {response.status} {body}")
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"proxy health check failed: {exc}") from exc


def main() -> int:
    args = parse_args()
    total = args.iterations * len(args.cases) * len(args.models)
    plan = {
        "endpoint": args.endpoint,
        "models": args.models,
        "cases": args.cases,
        "iterations_per_model_case": args.iterations,
        "total_requests": total,
        "concurrency": args.concurrency,
        "timeout_seconds": args.timeout,
        "max_response_chars": args.max_response_chars,
        "image": str(args.image) if "multimodal" in args.cases else None,
    }
    print(json.dumps(plan, ensure_ascii=False, indent=2), flush=True)
    if args.dry_run:
        return 0

    check_health(args.health_endpoint, args.timeout)

    image_b64 = None
    if "multimodal" in args.cases:
        image_b64 = base64.b64encode(args.image.read_bytes()).decode("ascii")

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    output_dir = args.output_dir or DEFAULT_RESULTS_ROOT / timestamp
    output_dir.mkdir(parents=True, exist_ok=False)
    jsonl_path = output_dir / "results.jsonl"

    items = [
        WorkItem(
            sequence=index + 1,
            case=case,
            model=model,
            request_id=str(uuid.uuid4()),
        )
        for index, (model, case) in enumerate(
            (model, case)
            for model in args.models
            for case in args.cases
            for _ in range(args.iterations)
        )
    ]
    random.Random(args.seed).shuffle(items)

    results: list[Result] = []
    started = time.perf_counter()
    with jsonl_path.open("w", encoding="utf-8") as jsonl, ThreadPoolExecutor(
        max_workers=args.concurrency
    ) as executor:
        futures = {
            executor.submit(
                send_request,
                item,
                args.endpoint,
                image_b64,
                args.timeout,
                args.max_response_chars,
            ): item
            for item in items
        }
        try:
            for completed, future in enumerate(as_completed(futures), start=1):
                result = future.result()
                results.append(result)
                jsonl.write(json.dumps(asdict(result), ensure_ascii=False) + "\n")
                jsonl.flush()
                if completed % args.progress_every == 0 or completed == total:
                    elapsed = time.perf_counter() - started
                    succeeded = sum(item.ok for item in results)
                    print(
                        f"progress={completed}/{total} success={succeeded} "
                        f"failed={completed - succeeded} elapsed={elapsed:.1f}s "
                        f"rate={completed / elapsed:.3f} req/s",
                        flush=True,
                    )
        except KeyboardInterrupt:
            print("Interrupted; completed records remain in results.jsonl", file=sys.stderr)
            for future in futures:
                future.cancel()
            return 130

    wall_seconds = time.perf_counter() - started
    summary = make_summary(results, args, wall_seconds)
    write_csv(output_dir / "results.csv", results)
    (output_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    write_markdown(output_dir / "summary.md", summary)

    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)
    print(f"results_dir={output_dir}", flush=True)
    return 0 if summary["overall"]["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
