#!/usr/bin/env python3
"""Tier 1 Real-Task A/B & Acceptance Zero-PII Telemetry Extractor.

Reads local CC Switch SQLite database in strictly read-only mode (?mode=ro)
and extracts anonymized true-billing token breakdown (fresh_input, cache_read,
cache_write, output), estimated cost, step count, latency, and TTFT for a
target session into schemas/tier1-ab-run.schema.json format.

Zero prompts, zero usernames, zero real session UUIDs are written to output.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sqlite3
import statistics
from contextlib import closing
from pathlib import Path
from typing import Any


def extract_from_cc_switch(db_path: Path, app_type: str, session_prefix: str) -> dict[str, Any]:
    with closing(sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=5)) as con:
        rows = con.execute(
            """
            SELECT model, input_tokens, output_tokens, cache_read_tokens,
                   cache_creation_tokens, total_cost_usd, latency_ms, first_token_ms,
                   created_at, input_token_semantics
            FROM proxy_request_logs
            WHERE app_type = ? AND session_id LIKE ?
            ORDER BY created_at ASC
            """,
            (app_type, f"{session_prefix}%"),
        ).fetchall()

    if not rows:
        raise RuntimeError(f"No rows found in cc-switch.db for app_type={app_type!r} prefix={session_prefix!r}")

    models: dict[str, int] = {}
    fresh_in = out_tok = cache_r = cache_w = 0
    cost_sum = 0.0
    latencies: list[float] = []
    ttfts: list[float] = []
    timestamps: list[int] = []

    for m, it, ot, cr, cw, cost, lat, ttft, ts, _sem in rows:
        models[m or "unknown"] = models.get(m or "unknown", 0) + 1
        fresh_in += int(it or 0)
        out_tok += int(ot or 0)
        cache_r += int(cr or 0)
        cache_w += int(cw or 0)
        cost_sum += float(cost or 0.0)
        if lat is not None and lat > 0:
            latencies.append(float(lat))
        if ttft is not None and ttft > 0:
            ttfts.append(float(ttft))
        if ts is not None:
            timestamps.append(int(ts))

    primary_model = max(models.items(), key=lambda kv: kv[1])[0]
    wall_s = round(max(timestamps) - min(timestamps), 1) if len(timestamps) >= 2 else None
    return {
        "model": primary_model,
        "steps": len(rows),
        "wall_time_s": wall_s,
        "latency_ms_min": round(min(latencies), 1) if latencies else None,
        "latency_ms_median": round(statistics.median(latencies), 1) if latencies else None,
        "latency_ms_max": round(max(latencies), 1) if latencies else None,
        "ttft_ms_median": round(statistics.median(ttfts), 1) if ttfts else None,
        "tokens": {
            "fresh_input": fresh_in,
            "cache_read": cache_r,
            "cache_write": cache_w,
            "output": out_tok,
        },
        "cost_usd_est": round(cost_sum, 4),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract zero-PII Tier 1 telemetry from CC Switch SQLite.")
    parser.add_argument("--db", type=str, default=str(Path.home() / ".cc-switch" / "cc-switch.db"))
    parser.add_argument("--app-type", type=str, default="agy")
    parser.add_argument("--session-prefix", type=str, required=True, help="First 6+ hex chars of session_id (never written verbatim)")
    parser.add_argument("--experiment-id", type=str, required=True)
    parser.add_argument("--design-mode", choices=["paired-AB", "paired-BA", "single-acceptance"], default="single-acceptance")
    parser.add_argument("--verdict", choices=["adopted", "keep-default", "conditional", "inconclusive", "acceptance-passed"], default="acceptance-passed")
    parser.add_argument("--task-summary", type=str, required=True)
    parser.add_argument("--repo-under-test", type=str, default="unspecified")
    parser.add_argument("--arm-id", type=str, default="A")
    parser.add_argument("--label", type=str, required=True)
    parser.add_argument("--harness-name", type=str, default="Google Antigravity")
    parser.add_argument("--harness-version", type=str, default="2.35.1")
    parser.add_argument("--exec-env", type=str, required=True)
    parser.add_argument("--sandbox-mode", type=str, required=True)
    parser.add_argument("--reasoning-effort", type=str, default="high")
    parser.add_argument("--wall-time-s", type=float, default=None, help="Optional override for end-to-end wall time")
    parser.add_argument("--tests-passed", type=int, default=None)
    parser.add_argument("--tests-total", type=int, default=None)
    parser.add_argument("--test-duration-s", type=float, default=None)
    parser.add_argument("--quality-notes", type=str, default="")
    parser.add_argument("--command-failures", type=int, default=0)
    parser.add_argument("--manual-interventions", type=int, default=0)
    parser.add_argument("--append-to", type=str, default=None, help="Append arm to an existing Tier 1 JSON file")
    parser.add_argument("--out", type=str, default=None)
    args = parser.parse_args()

    stats = extract_from_cc_switch(Path(args.db), args.app_type, args.session_prefix)
    arm = {
        "arm_id": args.arm_id,
        "label": args.label,
        "harness": args.harness_name,
        "harness_version": args.harness_version,
        "exec_env": args.exec_env,
        "sandbox_mode": args.sandbox_mode,
        "model": stats["model"],
        "reasoning_effort": args.reasoning_effort,
        "steps": stats["steps"],
        "wall_time_s": args.wall_time_s if args.wall_time_s is not None else stats["wall_time_s"],
        "latency_ms_min": stats["latency_ms_min"],
        "latency_ms_median": stats["latency_ms_median"],
        "latency_ms_max": stats["latency_ms_max"],
        "ttft_ms_median": stats["ttft_ms_median"],
        "tokens": stats["tokens"],
        "cost_usd_est": stats["cost_usd_est"],
        "command_failures": args.command_failures,
        "manual_interventions": args.manual_interventions,
        "telemetry_source": "cc-switch-sqlite-readonly",
    }

    if args.append_to:
        target = Path(args.append_to)
        doc = json.loads(target.read_text(encoding="utf-8"))
        doc["arms"] = [a for a in doc["arms"] if a["arm_id"] != arm["arm_id"]] + [arm]
        target.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"TIER1_ARM_APPENDED={target.name} arm={arm['arm_id']} steps={arm['steps']} cost=${arm['cost_usd_est']}")
        return 0

    today = dt.date.today().isoformat()
    passed = True if args.tests_total is None else (args.tests_passed == args.tests_total)
    doc = {
        "schema_version": "1.0",
        "run_id": f"{today}_{args.experiment_id.lower()}",
        "experiment_id": args.experiment_id,
        "recorded_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "design_mode": args.design_mode,
        "verdict": args.verdict,
        "task_summary": args.task_summary,
        "repo_under_test": args.repo_under_test,
        "billing_mode": "estimated_public_price",
        "evidence_grade": "C+",
        "quality_gate": {
            "passed": passed,
            "tests_passed": args.tests_passed,
            "tests_total": args.tests_total,
            "test_duration_s": args.test_duration_s,
            "veto_triggered": not passed,
            "notes": args.quality_notes,
        },
        "arms": [arm],
    }

    repo_root = Path(__file__).resolve().parent.parent
    out_path = Path(args.out) if args.out else repo_root / "data" / "benchmarks" / "tier1" / f"{today}_{args.experiment_id.lower()}.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"TIER1_WRITTEN={out_path.name} steps={arm['steps']} cost=${arm['cost_usd_est']} tokens={arm['tokens']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
