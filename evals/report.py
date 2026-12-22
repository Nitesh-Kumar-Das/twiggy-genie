import json
import re
from datetime import UTC, datetime
from pathlib import Path
from statistics import mean
from typing import Any

import httpx

Result = dict[str, Any]


def percentile(values: list[int], share: float) -> int:
    if not values:
        return 0
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, round(share * (len(ordered) - 1)))]


def _dones(results: list[Result]) -> list[dict[str, Any]]:
    return [t["done"] for r in results for t in r["turns"] if t["done"]]


def metrics(results: list[Result]) -> dict[str, Any]:
    dones = _dones(results)
    turn_ms = [t["wall_ms"] for r in results for t in r["turns"]]
    intent_ms = [sum(t["wall_ms"] for t in r["turns"]) for r in results]
    return {
        "intents": len(results),
        "success_pct": round(100 * sum(r["success"] for r in results) / len(results), 1),
        "violations": sum(sum(r["violations"].values()) for r in results),
        "avg_tool_calls": round(sum(d["tool_calls"] for d in dones) / len(results), 2),
        "avg_turns": round(mean(len(r["turns"]) for r in results), 2),
        "turn_ms_p50": percentile(turn_ms, 0.5),
        "turn_ms_p95": percentile(turn_ms, 0.95),
        "intent_ms_p50": percentile(intent_ms, 0.5),
        "intent_ms_p95": percentile(intent_ms, 0.95),
        "tokens_in": sum(d["usage"]["prompt_tokens"] for d in dones),
        "tokens_out": sum(d["usage"]["completion_tokens"] for d in dones),
        "cost_usd": round(sum(d["usage"]["cost_usd"] for d in dones), 4),
    }


def failures(results: list[Result]) -> list[dict[str, Any]]:
    return [
        {
            "id": r["id"],
            "text": r["text"],
            "city": r["profile"]["city"],
            "failed_checks": [k for k, ok in r["checks"].items() if not ok],
            "violations": {k: v for k, v in r["violations"].items() if v},
            "errors": r["errors"],
            "last_reply": r["turns"][-1]["reply"][:300] if r["turns"] else "",
        }
        for r in results
        if not r["success"]
    ]


def model_of(rounds: list[list[Result]]) -> str:
    models = {d.get("model", "") for results in rounds for d in _dones(results)}
    return ",".join(sorted(m for m in models if m)) or "unknown"


def table(summary: dict[str, Any]) -> str:
    overall = summary["overall"]
    rows = [
        f"Model `{summary['model']}` | server git {summary['server_version'][:7]}"
        f" | {summary['base_url']} | {summary['timestamp']}",
        "",
        "| Scope | Intents | Task success | Violations | Avg tool calls | Avg turns"
        " | Turn p50/p95 ms | Intent p50/p95 ms | Tokens in/out | Cost USD |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    scopes = [("all", overall)] + list(summary["by_category"].items())
    for name, m in scopes:
        rows.append(
            f"| {name} | {m['intents']} | {m['success_pct']}% | {m['violations']}"
            f" | {m['avg_tool_calls']} | {m['avg_turns']} | {m['turn_ms_p50']}/{m['turn_ms_p95']}"
            f" | {m['intent_ms_p50']}/{m['intent_ms_p95']} | {m['tokens_in']}/{m['tokens_out']}"
            f" | {m['cost_usd']} |"
        )
    if len(summary["round_success_pct"]) > 1:
        rounds = summary["round_success_pct"]
        rows.append(
            f"\nSuccess per round: {rounds} | mean {mean(rounds):.1f}% | min {min(rounds)}%"
        )
    rows.append(f"\nFailures: {len(summary['failures'])}")
    for f in summary["failures"]:
        why = f["failed_checks"] or f["errors"][:1]
        rows.append(f"- {f['id']} ({f['city']}) {f['text'][:60]!r}: {why}")
    return "\n".join(rows)


def write_results(
    folder: Path, base_url: str, rounds: list[list[Result]], expected_model: str
) -> dict[str, Any]:
    everything = [r for results in rounds for r in results]
    model = model_of(rounds)
    if expected_model and model != expected_model:
        raise SystemExit(f"server ran model {model!r}, expected {expected_model!r}")
    categories = sorted({r["category"] for r in everything})
    version = httpx.get(f"{base_url}/healthz", timeout=30).json().get("version", "unknown")
    summary = {
        "timestamp": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "base_url": base_url,
        "model": model,
        "server_version": version,
        "overall": metrics(everything),
        "by_category": {
            c: metrics([r for r in everything if r["category"] == c]) for c in categories
        },
        "round_success_pct": [metrics(results)["success_pct"] for results in rounds],
        "violations": sum(sum(r["violations"].values()) for r in everything),
        "failures": failures(everything),
    }
    summary["table"] = table(summary)
    folder.mkdir(exist_ok=True)
    stamp = summary["timestamp"].replace(":", "").replace("-", "")
    name = f"{stamp}_{re.sub(r'[^A-Za-z0-9.-]+', '-', model)}.json"
    payload = {**summary, "rounds": rounds}
    (folder / name).write_text(json.dumps(payload, indent=1, ensure_ascii=False), encoding="utf-8")
    (folder / "latest.md").write_text(summary["table"] + "\n", encoding="utf-8")
    summary["file"] = str(folder / name)
    return summary
