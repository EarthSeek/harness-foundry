#!/usr/bin/env python3
"""Read-only CC Switch telemetry baseline & Codex text-only tool-output analyzer (stdlib-only).

Safety & Privacy Guarantees:
  - Strictly ZERO disk writes (`sys.dont_write_bytecode = True`, SQLite opened via `mode=ro` URI).
  - NEVER reads prompts, provider credentials, API keys, endpoints, error messages, or user text.
  - Explicitly distinguishes CC Switch public-rate USD estimates (`*_session` logs x price table)
    from actual cloud API invoices or subscription deductions.
  - Excludes image payloads (`input_image` / `image_url` / `data:image/...`) when analyzing
    Codex session tool outputs. Note: Codex session JSONL records tool output text before
    final model-context truncation (~48 KB / ~10k token cap), so JSONL char counts are NOT
    guaranteed equal to the final truncated length seen by the model.

Usage:
  python -B -X utf8 scripts/usage_baseline.py --lang zh
  python -B -X utf8 scripts/usage_baseline.py --detail-app agy --include-codex-output-stats --lang zh
  python -B -X utf8 scripts/usage_baseline.py --db /path/to/cc-switch.db --json
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse
import json
import re
import sqlite3
import statistics
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DATA_URI_IMAGE_RX = re.compile(r"data:image/[a-zA-Z0-9.+-]+;base64,[A-Za-z0-9+/=]+")
DEFAULT_DB_PATH = Path.home() / ".cc-switch" / "cc-switch.db"
DEFAULT_CODEX_SESSIONS_DIR = Path.home() / ".codex" / "sessions"


def _sqlite_readonly_uri(db_path: Path) -> str:
    resolved = db_path.resolve()
    wal_path = Path(f"{resolved}-wal")
    query = "mode=ro" if wal_path.is_file() else "mode=ro&immutable=1"
    return f"{resolved.as_uri()}?{query}"


def _open_readonly_sqlite(db_path: Path) -> sqlite3.Connection:
    if not db_path.is_file():
        raise FileNotFoundError(f"CC Switch SQLite database not found: {db_path}")
    return sqlite3.connect(_sqlite_readonly_uri(db_path), uri=True)


def _fresh_tokens(input_tokens: int, cache_read_tokens: int, semantics: int | None) -> int:
    """Normalize fresh (non-cached) input tokens according to CC Switch `input_token_semantics`.

    - semantics == 1 (inclusive, e.g. OpenAI Responses / Codex): `input_tokens` includes `cache_read_tokens`.
    - semantics in (0, 2, None) (exclusive, e.g. Anthropic / Gemini / Antigravity / DeepSeek):
      `input_tokens` already excludes `cache_read_tokens`.
    """
    if semantics == 1:
        return max(0, input_tokens - cache_read_tokens)
    return max(0, input_tokens)


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, max(0, int(len(sorted_vals) * pct)))
    return float(sorted_vals[idx])


def analyze_cc_switch_db(
    db_path: Path,
    *,
    days: int = 30,
    all_time: bool = False,
    detail_app: str = "agy",
) -> dict[str, Any]:
    con = _open_readonly_sqlite(db_path)
    try:
        cur = con.cursor()
        tables = {
            r[0]
            for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        if "proxy_request_logs" not in tables:
            raise ValueError("Table 'proxy_request_logs' not found in SQLite database.")

        cols = {r[1] for r in cur.execute("PRAGMA table_info('proxy_request_logs')").fetchall()}
        ts_col = "created_at" if "created_at" in cols else None
        has_sem = "input_token_semantics" in cols
        has_src = "data_source" in cols
        has_mult = "cost_multiplier" in cols
        has_sess = "session_id" in cols
        has_lat = "latency_ms" in cols

        min_ts, max_ts = (None, None)
        cutoff_ts = None
        if ts_col:
            min_ts, max_ts = cur.execute(
                f"SELECT MIN({ts_col}), MAX({ts_col}) FROM proxy_request_logs"
            ).fetchone()
            if not all_time and max_ts is not None and days > 0:
                cutoff_ts = int(max_ts) - days * 86400

        where_clause = f"WHERE {ts_col} >= ?" if (ts_col and cutoff_ts is not None) else ""
        params: tuple[Any, ...] = (cutoff_ts,) if (ts_col and cutoff_ts is not None) else ()

        select_sql = f"""
            SELECT
                COALESCE(app_type, 'unknown') AS app_type,
                COALESCE(model, request_model, 'unknown') AS model,
                {'input_token_semantics' if has_sem else 'NULL'} AS sem,
                {'COALESCE(data_source, "")' if has_src else '""'} AS data_source,
                {'COALESCE(CAST(cost_multiplier AS REAL), 1.0)' if has_mult else '1.0'} AS cost_mult,
                {'COALESCE(session_id, "")' if has_sess else '""'} AS session_id,
                {'latency_ms' if has_lat else 'NULL'} AS latency_ms,
                COALESCE(input_tokens, 0) AS inp,
                COALESCE(cache_read_tokens, 0) AS cr,
                COALESCE(cache_creation_tokens, 0) AS cw,
                COALESCE(output_tokens, 0) AS outp,
                COALESCE(input_cost_usd, 0.0) AS ic,
                COALESCE(cache_read_cost_usd, 0.0) AS crc,
                COALESCE(cache_creation_cost_usd, 0.0) AS cwc,
                COALESCE(output_cost_usd, 0.0) AS oc,
                COALESCE(total_cost_usd, 0.0) AS tc
            FROM proxy_request_logs
            {where_clause}
        """

        app_acc: dict[str, dict[str, Any]] = {}
        model_acc: dict[str, dict[str, Any]] = {}
        data_sources: dict[str, int] = {}
        multipliers: set[float] = set()

        for row in cur.execute(select_sql, params):
            (
                app,
                model,
                sem,
                dsrc,
                cmult,
                sess_id,
                lat_ms,
                inp,
                cr,
                cw,
                outp,
                ic,
                crc,
                cwc,
                oc,
                tc,
            ) = row
            fresh = _fresh_tokens(int(inp), int(cr), sem)
            cr_i, cw_i, out_i = int(cr), int(cw), int(outp)
            ic_f, crc_f, cwc_f, oc_f, tc_f = float(ic), float(crc), float(cwc), float(oc), float(tc)

            dsrc_key = str(dsrc or "unknown")
            data_sources[dsrc_key] = data_sources.get(dsrc_key, 0) + 1
            multipliers.add(round(float(cmult or 1.0), 4))

            a = app_acc.setdefault(
                app,
                {
                    "app_type": app,
                    "requests": 0,
                    "sessions": set(),
                    "latencies_ms": [],
                    "fresh_tokens": 0,
                    "cache_read_tokens": 0,
                    "cache_creation_tokens": 0,
                    "output_tokens": 0,
                    "input_cost_usd": 0.0,
                    "cache_read_cost_usd": 0.0,
                    "cache_creation_cost_usd": 0.0,
                    "output_cost_usd": 0.0,
                    "total_cost_usd": 0.0,
                },
            )
            a["requests"] += 1
            if sess_id:
                a["sessions"].add(sess_id)
            if lat_ms is not None and float(lat_ms) > 0:
                a["latencies_ms"].append(float(lat_ms))
            a["fresh_tokens"] += fresh
            a["cache_read_tokens"] += cr_i
            a["cache_creation_tokens"] += cw_i
            a["output_tokens"] += out_i
            a["input_cost_usd"] += ic_f
            a["cache_read_cost_usd"] += crc_f
            a["cache_creation_cost_usd"] += cwc_f
            a["output_cost_usd"] += oc_f
            a["total_cost_usd"] += tc_f

            if app == detail_app:
                m = model_acc.setdefault(
                    model,
                    {
                        "model": model,
                        "requests": 0,
                        "fresh_tokens": 0,
                        "cache_read_tokens": 0,
                        "cache_creation_tokens": 0,
                        "output_tokens": 0,
                        "input_cost_usd": 0.0,
                        "cache_read_cost_usd": 0.0,
                        "cache_creation_cost_usd": 0.0,
                        "output_cost_usd": 0.0,
                        "total_cost_usd": 0.0,
                    },
                )
                m["requests"] += 1
                m["fresh_tokens"] += fresh
                m["cache_read_tokens"] += cr_i
                m["cache_creation_tokens"] += cw_i
                m["output_tokens"] += out_i
                m["input_cost_usd"] += ic_f
                m["cache_read_cost_usd"] += crc_f
                m["cache_creation_cost_usd"] += cwc_f
                m["output_cost_usd"] += oc_f
                m["total_cost_usd"] += tc_f

        # Date-split pricing check for gemini-4-carbon-high (pre-2026-12-01: $2/$0.10/$10 vs >=2026-12-01: $4/$0.20/$20)
        carbon_date_split: list[dict[str, Any]] = []
        carbon_overestimate_usd = 0.0
        carbon_overestimate_in_usd = 0.0
        carbon_overestimate_cr_usd = 0.0
        if detail_app == "agy" and ts_col:
            dec1_ts = int(datetime(2026, 12, 1, 0, 0, 0, tzinfo=timezone.utc).timestamp())
            split_where = f"WHERE app_type = 'agy' AND COALESCE(model, request_model, '') = 'gemini-4-carbon-high'"
            split_params: list[Any] = [dec1_ts]
            if cutoff_ts is not None:
                split_where += f" AND {ts_col} >= ?"
                split_params.append(cutoff_ts)
            for r in cur.execute(
                f"""
                SELECT
                    CASE WHEN {ts_col} < ? THEN '<2026-12-01' ELSE '>=2026-12-01' END AS period,
                    COUNT(*) AS n,
                    SUM(COALESCE(input_tokens, 0)) AS inp,
                    SUM(COALESCE(cache_read_tokens, 0)) AS cr,
                    SUM(COALESCE(output_tokens, 0)) AS outp,
                    SUM(COALESCE(input_cost_usd, 0.0)) AS ic,
                    SUM(COALESCE(cache_read_cost_usd, 0.0)) AS crc,
                    SUM(COALESCE(output_cost_usd, 0.0)) AS oc,
                    SUM(COALESCE(total_cost_usd, 0.0)) AS tc
                FROM proxy_request_logs
                {split_where}
                GROUP BY period
                ORDER BY period
                """,
                tuple(split_params),
            ).fetchall():
                period, n, inp, cr, outp, ic, crc, oc, tc = r
                in_rate = (ic * 1e6 / inp) if inp > 0 else 0.0
                cr_rate = (crc * 1e6 / cr) if cr > 0 else 0.0
                out_rate = (oc * 1e6 / outp) if outp > 0 else 0.0
                exp_in_r, exp_cr_r, exp_out_r = (2.0, 0.10, 10.0) if period == "<2026-12-01" else (4.0, 0.20, 20.0)
                exp_ic = inp * exp_in_r / 1e6
                exp_crc = cr * exp_cr_r / 1e6
                exp_oc = outp * exp_out_r / 1e6
                exp_tc = exp_ic + exp_crc + exp_oc
                over_tc = tc - exp_tc
                if period == "<2026-12-01" and over_tc > 0.01:
                    carbon_overestimate_usd = round(over_tc, 4)
                    carbon_overestimate_in_usd = round(ic - exp_ic, 4)
                    carbon_overestimate_cr_usd = round(crc - exp_crc, 4)
                carbon_date_split.append(
                    {
                        "model": "gemini-4-carbon-high",
                        "period": period,
                        "requests": int(n),
                        "fresh_tokens": int(inp),
                        "cache_read_tokens": int(cr),
                        "output_tokens": int(outp),
                        "recorded_rates_usd_per_1m": {
                            "fresh": round(in_rate, 4),
                            "cache_read": round(cr_rate, 4),
                            "output": round(out_rate, 4),
                        },
                        "expected_rates_usd_per_1m": {
                            "fresh": exp_in_r,
                            "cache_read": exp_cr_r,
                            "output": exp_out_r,
                        },
                        "recorded_total_usd": round(tc, 4),
                        "expected_total_usd": round(exp_tc, 4),
                        "overestimate_usd": round(over_tc, 4),
                    }
                )

        # Read historical usage_daily_rollups range (metadata only, separate from proxy_request_logs)
        rollups_summary: list[dict[str, Any]] = []
        if "usage_daily_rollups" in tables:
            for r in cur.execute(
                """
                SELECT app_type, MIN(date), MAX(date), SUM(request_count), ROUND(SUM(total_cost_usd), 2)
                FROM usage_daily_rollups
                GROUP BY app_type
                ORDER BY SUM(total_cost_usd) DESC
                """
            ).fetchall():
                rollups_summary.append(
                    {
                        "app_type": r[0],
                        "min_date": r[1],
                        "max_date": r[2],
                        "request_count": int(r[3] or 0),
                        "total_cost_usd": float(r[4] or 0.0),
                    }
                )
    finally:
        con.close()

    apps_list: list[dict[str, Any]] = []
    grand_total_usd = 0.0
    grand_requests = 0
    for a in sorted(app_acc.values(), key=lambda x: x["total_cost_usd"], reverse=True):
        lats = sorted(a["latencies_ms"])
        denom = a["fresh_tokens"] + a["cache_read_tokens"] + a["cache_creation_tokens"]
        hit_pct = round(a["cache_read_tokens"] * 100.0 / denom, 2) if denom > 0 else 0.0
        sess_cnt = len(a["sessions"])
        tot = a["total_cost_usd"]
        grand_total_usd += tot
        grand_requests += a["requests"]
        apps_list.append(
            {
                "app_type": a["app_type"],
                "requests": a["requests"],
                "sessions": sess_cnt,
                "req_per_session": round(a["requests"] / sess_cnt, 1) if sess_cnt > 0 else None,
                "p50_latency_s": round(statistics.median(lats) / 1000.0, 2) if lats else None,
                "p90_latency_s": round(_percentile(lats, 0.90) / 1000.0, 2) if lats else None,
                "fresh_tokens": a["fresh_tokens"],
                "cache_read_tokens": a["cache_read_tokens"],
                "cache_creation_tokens": a["cache_creation_tokens"],
                "output_tokens": a["output_tokens"],
                "cache_hit_pct": hit_pct,
                "input_cost_usd": round(a["input_cost_usd"], 4),
                "cache_read_cost_usd": round(a["cache_read_cost_usd"], 4),
                "cache_creation_cost_usd": round(a["cache_creation_cost_usd"], 4),
                "output_cost_usd": round(a["output_cost_usd"], 4),
                "total_cost_usd": round(tot, 4),
                "fresh_to_cache_cost_ratio": (
                    round(a["input_cost_usd"] / a["cache_read_cost_usd"], 2)
                    if a["cache_read_cost_usd"] > 0
                    else None
                ),
            }
        )

    models_list: list[dict[str, Any]] = []
    for m in sorted(model_acc.values(), key=lambda x: x["total_cost_usd"], reverse=True):
        denom = m["fresh_tokens"] + m["cache_read_tokens"] + m["cache_creation_tokens"]
        hit_pct = round(m["cache_read_tokens"] * 100.0 / denom, 2) if denom > 0 else 0.0
        in_rate = (m["input_cost_usd"] * 1e6 / m["fresh_tokens"]) if m["fresh_tokens"] > 0 else 0.0
        cr_rate = (m["cache_read_cost_usd"] * 1e6 / m["cache_read_tokens"]) if m["cache_read_tokens"] > 0 else 0.0
        out_rate = (m["output_cost_usd"] * 1e6 / m["output_tokens"]) if m["output_tokens"] > 0 else 0.0
        price_ratio = round(in_rate / cr_rate, 2) if cr_rate > 0 else None
        breakeven_hit = round((price_ratio / (price_ratio + 1.0)) * 100.0, 2) if price_ratio else None
        models_list.append(
            {
                "model": m["model"],
                "requests": m["requests"],
                "fresh_tokens": m["fresh_tokens"],
                "cache_read_tokens": m["cache_read_tokens"],
                "output_tokens": m["output_tokens"],
                "cache_hit_pct": hit_pct,
                "fresh_usd_per_1m": round(in_rate, 4),
                "cache_read_usd_per_1m": round(cr_rate, 4),
                "output_usd_per_1m": round(out_rate, 4),
                "unit_price_ratio_in_over_cr": price_ratio,
                "breakeven_cache_hit_pct": breakeven_hit,
                "input_cost_usd": round(m["input_cost_usd"], 4),
                "cache_read_cost_usd": round(m["cache_read_cost_usd"], 4),
                "output_cost_usd": round(m["output_cost_usd"], 4),
                "total_cost_usd": round(m["total_cost_usd"], 4),
                "fresh_to_cache_cost_ratio": (
                    round(m["input_cost_usd"] / m["cache_read_cost_usd"], 2)
                    if m["cache_read_cost_usd"] > 0
                    else None
                ),
            }
        )

    # Determine cost basis transparently
    all_session_logs = bool(data_sources) and all("session" in k.lower() for k in data_sources)
    cost_basis = (
        "public_rate_estimate_from_session_logs"
        if all_session_logs
        else "mixed_or_proxy_rate_estimate"
    )

    detail_summary = next((x for x in apps_list if x["app_type"] == detail_app), None)
    detail_explanation: dict[str, Any] | None = None
    if detail_summary and models_list:
        in_eff = (
            detail_summary["input_cost_usd"] * 1e6 / detail_summary["fresh_tokens"]
            if detail_summary["fresh_tokens"] > 0
            else 0.0
        )
        cr_eff = (
            detail_summary["cache_read_cost_usd"] * 1e6 / detail_summary["cache_read_tokens"]
            if detail_summary["cache_read_tokens"] > 0
            else 0.0
        )
        w_price_ratio = round(in_eff / cr_eff, 2) if cr_eff > 0 else None
        w_breakeven = round((w_price_ratio / (w_price_ratio + 1.0)) * 100.0, 2) if w_price_ratio else None
        detail_explanation = {
            "app_type": detail_app,
            "fresh_cost_usd": detail_summary["input_cost_usd"],
            "cache_read_cost_usd": detail_summary["cache_read_cost_usd"],
            "fresh_to_cache_cost_ratio": detail_summary["fresh_to_cache_cost_ratio"],
            "weighted_fresh_usd_per_1m": round(in_eff, 4),
            "weighted_cache_read_usd_per_1m": round(cr_eff, 4),
            "weighted_unit_price_ratio": w_price_ratio,
            "breakeven_cache_hit_pct": w_breakeven,
            "observed_cache_hit_pct": detail_summary["cache_hit_pct"],
        }

    window_start = (
        datetime.fromtimestamp(max(min_ts or 0, cutoff_ts or 0), tz=timezone.utc).strftime("%Y-%m-%d")
        if max_ts is not None
        else "N/A"
    )
    window_end = (
        datetime.fromtimestamp(max_ts, tz=timezone.utc).strftime("%Y-%m-%d")
        if max_ts is not None
        else "N/A"
    )

    return {
        "schema": "harness-foundry-usage-baseline/v1.0",
        "window": {
            "mode": "all_time" if all_time else f"last_{days}_days",
            "start_utc": window_start,
            "end_utc": window_end,
            "requests_total": grand_requests,
            "estimated_total_usd": round(grand_total_usd, 4),
        },
        "cost_basis": {
            "kind": cost_basis,
            "is_actual_billed_invoice": False,
            "data_sources": data_sources,
            "cost_multipliers": sorted(multipliers),
            "note_zh": (
                "以下 USD 金额来自本地会话日志 Token 计数 × CC Switch 内置/配置的公开百万 Token 单价表"
                "（按公开价折算），不等同于云端 API 实际扣费账单或订阅额度扣除。"
            ),
            "note_en": (
                "USD figures are computed from local session-log token counts multiplied by CC Switch's "
                "public per-1M price table (estimated public-rate equivalent), NOT actual invoiced cloud "
                "API charges or subscription quota deductions."
            ),
        },
        "apps": apps_list,
        "detail_app": detail_app,
        "detail_models": models_list,
        "detail_explanation": detail_explanation,
        "carbon_date_split": carbon_date_split,
        "carbon_overestimate_summary": (
            {
                "overestimate_total_usd": carbon_overestimate_usd,
                "overestimate_input_usd": carbon_overestimate_in_usd,
                "overestimate_cache_read_usd": carbon_overestimate_cr_usd,
                "adjusted_detail_app_total_usd": round(detail_summary["total_cost_usd"] - carbon_overestimate_usd, 4),
                "adjusted_detail_app_fresh_to_cache_ratio": (
                    round(
                        (detail_summary["input_cost_usd"] - carbon_overestimate_in_usd)
                        / (detail_summary["cache_read_cost_usd"] - carbon_overestimate_cr_usd),
                        2,
                    )
                    if (detail_summary["cache_read_cost_usd"] - carbon_overestimate_cr_usd) > 0
                    else None
                ),
            }
            if (detail_summary and carbon_overestimate_usd > 0)
            else None
        ),
        "historical_daily_rollups": rollups_summary,
    }


def analyze_codex_text_outputs(sessions_dir: Path) -> dict[str, Any]:
    """Measure Codex tool-output text lengths strictly excluding images and reflecting post-truncation text."""
    if not sessions_dir.is_dir():
        return {"found": False, "sessions_scanned": 0, "tool_outputs": 0}

    files = sorted(sessions_dir.rglob("*.jsonl"))
    text_lens: list[int] = []
    images_excluded = 0
    image_bytes_excluded = 0
    trunc_markers = 0

    for fp in files:
        try:
            lines = fp.read_text(encoding="utf-8", errors="ignore").splitlines()
        except OSError:
            continue
        for ln in lines:
            if not ln.strip():
                continue
            try:
                obj = json.loads(ln)
            except Exception:
                continue
            if obj.get("type") != "response_item":
                continue
            pl = obj.get("payload") or {}
            if pl.get("type") not in ("function_call_output", "custom_tool_call_output"):
                continue
            out = pl.get("output")
            parts: list[str] = []
            if isinstance(out, str):
                cleaned = DATA_URI_IMAGE_RX.sub("", out)
                if len(cleaned) != len(out):
                    images_excluded += 1
                    image_bytes_excluded += len(out) - len(cleaned)
                parts.append(cleaned)
            elif isinstance(out, list):
                for elem in out:
                    if isinstance(elem, dict):
                        et = str(elem.get("type") or "")
                        if et in ("input_image", "image", "image_url") or "image_url" in elem:
                            images_excluded += 1
                            image_bytes_excluded += len(json.dumps(elem, ensure_ascii=False))
                            continue
                        t = elem.get("text")
                        if isinstance(t, str):
                            cleaned = DATA_URI_IMAGE_RX.sub("", t)
                            if len(cleaned) != len(t):
                                images_excluded += 1
                                image_bytes_excluded += len(t) - len(cleaned)
                            parts.append(cleaned)
                    elif isinstance(elem, str):
                        parts.append(elem)

            txt = "".join(parts)
            if "tokens truncated" in txt or "chars truncated" in txt or "Total output lines:" in txt:
                trunc_markers += 1
            text_lens.append(len(txt))

    if not text_lens:
        return {
            "found": True,
            "sessions_scanned": len(files),
            "tool_outputs": 0,
            "images_excluded": images_excluded,
            "image_bytes_excluded": image_bytes_excluded,
        }

    s = sorted(text_lens)
    n = len(s)
    tot = sum(s)
    over_8k = [x for x in s if x > 8000]
    over_16k = [x for x in s if x > 16000]
    over_40k = [x for x in s if x > 40000]

    return {
        "found": True,
        "sessions_scanned": len(files),
        "tool_outputs": n,
        "images_excluded": images_excluded,
        "image_bytes_excluded": image_bytes_excluded,
        "truncation_markers_seen": trunc_markers,
        "total_text_chars": tot,
        "p50_chars": s[n // 2],
        "p90_chars": int(_percentile([float(x) for x in s], 0.90)),
        "p95_chars": int(_percentile([float(x) for x in s], 0.95)),
        "p99_chars": int(_percentile([float(x) for x in s], 0.99)),
        "max_chars": s[-1],
        "over_8k_chars_count": len(over_8k),
        "over_8k_chars_pct_calls": round(len(over_8k) * 100.0 / n, 1),
        "over_8k_chars_share_pct": round(sum(over_8k) * 100.0 / tot, 1) if tot else 0.0,
        "over_16k_chars_count": len(over_16k),
        "over_16k_chars_pct_calls": round(len(over_16k) * 100.0 / n, 1),
        "over_16k_chars_share_pct": round(sum(over_16k) * 100.0 / tot, 1) if tot else 0.0,
        "over_40k_chars_count": len(over_40k),
        "note_zh": (
            "已剔除 input_image / image_url / data:image base64 图片负载；"
            "注意：Codex 会话 JSONL 保存的是写入会话历史前的工具输出文本，不等同于截断后模型最终看到的长度"
            "（Codex 送模前约存在 48,000 字节 / 10,000 token 上限），且字符占比不等同端到端账单降幅。"
        ),
        "note_en": (
            "Excludes input_image / image_url / data:image base64 payloads. "
            "Note: Codex session JSONL stores tool output text prior to final model-context truncation "
            "(~48,000 bytes / ~10,000-token cap), so JSONL length is NOT guaranteed equal to what the model "
            "ultimately saw, and char share is NOT a direct end-to-end billing reduction."
        ),
    }


def render_markdown(report: dict[str, Any], codex_stats: dict[str, Any] | None, lang: str) -> str:
    zh = lang == "zh"
    w = report["window"]
    cb = report["cost_basis"]
    lines: list[str] = []

    if zh:
        lines.append("## Harness Foundry — 只读 CC Switch 用量基线报告\n")
        lines.append(
            f"- **时间窗口**：`{w['start_utc']} .. {w['end_utc']}`（`{w['mode']}`） · "
            f"总请求 `{w['requests_total']:,}` · 公开价折算合计 **`${w['estimated_total_usd']:.2f}`**"
        )
        lines.append(f"- **金额口径**：{cb['note_zh']}")
        lines.append(f"- **数据源**：`{cb['data_sources']}` · `cost_multiplier={cb['cost_multipliers']}`\n")
        lines.append("| Harness | 请求数 | 会话数 | 中位延迟 | 缓存命中率 | 新输入 Tok | 缓存读 Tok | 输出 Tok | 公开价折算 USD (新输入/缓存读/写/输出) |")
        lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---|")
    else:
        lines.append("## Harness Foundry — Read-Only CC Switch Usage Baseline\n")
        lines.append(
            f"- **Window**: `{w['start_utc']} .. {w['end_utc']}` (`{w['mode']}`) · "
            f"Requests `{w['requests_total']:,}` · Public-rate estimate **`${w['estimated_total_usd']:.2f}`**"
        )
        lines.append(f"- **Cost Basis**: {cb['note_en']}")
        lines.append(f"- **Data Sources**: `{cb['data_sources']}` · `cost_multiplier={cb['cost_multipliers']}`\n")
        lines.append("| Harness | Reqs | Sessions | p50 Lat | Cache Hit | Fresh Tok | Cache Read Tok | Output Tok | Public-Rate USD (in/cr/cw/out) |")
        lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---|")

    for a in report["apps"]:
        lat = f"{a['p50_latency_s']:.2f}s" if a["p50_latency_s"] is not None else "—"
        sess = str(a["sessions"]) if a["sessions"] else "—"
        cost_str = (
            f"**${a['total_cost_usd']:.2f}** "
            f"(${a['input_cost_usd']:.2f} / ${a['cache_read_cost_usd']:.2f} / "
            f"${a['cache_creation_cost_usd']:.2f} / ${a['output_cost_usd']:.2f})"
        )
        lines.append(
            f"| `{a['app_type']}` | {a['requests']:,} | {sess} | {lat} | {a['cache_hit_pct']:.1f}% | "
            f"{a['fresh_tokens']:,} | {a['cache_read_tokens']:,} | {a['output_tokens']:,} | {cost_str} |"
        )

    if report["detail_models"]:
        dapp = report["detail_app"]
        exp = report.get("detail_explanation") or {}
        if zh:
            lines.append(f"\n### 按模型拆解：`{dapp}`（新输入 / 缓存读 / 输出与单价）\n")
            lines.append("| 模型 | 请求数 | 缓存命中率 | 新输入 Tok (单价) | 缓存读 Tok (单价) | 输出 Tok (单价) | 单价比(新/缓) | 折算 USD (新/缓/出) | 新输入/缓存读费用比 |")
            lines.append("|---|---:|---:|---|---|---|---:|---|---:|")
        else:
            lines.append(f"\n### Per-Model Breakdown: `{dapp}` (Fresh / Cache Read / Output & Unit Rates)\n")
            lines.append("| Model | Reqs | Cache Hit | Fresh Tok ($/1M) | Cache Read Tok ($/1M) | Output Tok ($/1M) | Price Ratio | Est USD (in/cr/out) | Fresh/CR Cost |")
            lines.append("|---|---:|---:|---|---|---|---:|---|---:|")

        for m in report["detail_models"]:
            pr = f"{m['unit_price_ratio_in_over_cr']:.1f}×" if m["unit_price_ratio_in_over_cr"] else "—"
            fr = f"{m['fresh_to_cache_cost_ratio']:.2f}×" if m["fresh_to_cache_cost_ratio"] is not None else "—"
            lines.append(
                f"| `{m['model']}` | {m['requests']:,} | {m['cache_hit_pct']:.1f}% | "
                f"{m['fresh_tokens']:,} (${m['fresh_usd_per_1m']:.2f}) | "
                f"{m['cache_read_tokens']:,} (${m['cache_read_usd_per_1m']:.3f}) | "
                f"{m['output_tokens']:,} (${m['output_usd_per_1m']:.2f}) | {pr} | "
                f"${m['total_cost_usd']:.2f} (${m['input_cost_usd']:.2f}/${m['cache_read_cost_usd']:.2f}/${m['output_cost_usd']:.2f}) | {fr} |"
            )

        if exp and exp.get("fresh_to_cache_cost_ratio") is not None:
            per_model_ratios = sorted(
                {
                    m["unit_price_ratio_in_over_cr"]
                    for m in report["detail_models"]
                    if m.get("unit_price_ratio_in_over_cr")
                }
            )
            if len(per_model_ratios) == 1:
                pmr = per_model_ratios[0]
                pm_disc = round((1.0 - 1.0 / pmr) * 100.0, 1)
                pm_be = round((pmr / (pmr + 1.0)) * 100.0, 2)
                pm_zh = f"各模型新输入/缓存读单价比均为 `{pmr}×`（{pm_disc}% 缓存折扣，单模型盈亏平衡命中率 `{pm_be}%`），叠加高单价模型命中率偏低带来的权重倾斜后，"
                pm_en = f"Every model has a `{pmr}×` fresh/cache-read unit-price ratio ({pm_disc}% cache discount; per-model breakeven `{pm_be}%`); combined with lower hit rates on higher-priced models, "
            else:
                pm_zh = ""
                pm_en = ""
            if zh:
                lines.append(
                    f"\n> **数学归因**：`{dapp}` {pm_zh}加权新输入单价 `${exp['weighted_fresh_usd_per_1m']:.2f}/1M`、"
                    f"缓存读单价 `${exp['weighted_cache_read_usd_per_1m']:.3f}/1M`（加权单价比 **`{exp['weighted_unit_price_ratio']}×`**，"
                    f"加权盈亏平衡命中率 **`{exp['breakeven_cache_hit_pct']}%`**）。"
                    f"因实测整体命中率 **`{exp['observed_cache_hit_pct']}%`** 低于 `{exp['breakeven_cache_hit_pct']}%`，"
                    f"导致新输入折算费（`${exp['fresh_cost_usd']:.2f}`）为缓存读折算费（`${exp['cache_read_cost_usd']:.2f}`）的 **`{exp['fresh_to_cache_cost_ratio']}×`**。"
                )
            else:
                lines.append(
                    f"\n> **Cost Ratio Math**: For `{dapp}`, {pm_en}weighted fresh-input rate is `${exp['weighted_fresh_usd_per_1m']:.2f}/1M` "
                    f"vs cache-read `${exp['weighted_cache_read_usd_per_1m']:.3f}/1M` (weighted ratio **`{exp['weighted_unit_price_ratio']}×`**, "
                    f"breakeven cache hit **`{exp['breakeven_cache_hit_pct']}%`**). Because observed hit rate "
                    f"is **`{exp['observed_cache_hit_pct']}%`** (< `{exp['breakeven_cache_hit_pct']}%`), estimated fresh-input cost "
                    f"(`${exp['fresh_cost_usd']:.2f}`) is **`{exp['fresh_to_cache_cost_ratio']}×`** cache-read cost (`${exp['cache_read_cost_usd']:.2f}`)."
                )

    if report.get("carbon_date_split"):
        if zh:
            lines.append("\n#### `gemini-4-carbon-high` 调价日期分界核查（`2026-12-01` 前 `$2/$0.10/$10` vs 后 `$4/$0.20/$20`）\n")
            lines.append("| 区间 | 请求数 | 新输入 / 缓存读 / 输出 Tok | CC Switch 记录单价 | 对应期公开单价 | 记录 USD | 按期折算 USD | 差额（高估） |")
            lines.append("|---|---:|---|---|---|---:|---:|---:|")
        else:
            lines.append("\n#### `gemini-4-carbon-high` Pricing Date-Split Check (`<2026-12-01` `$2/$0.10/$10` vs `>=2026-12-01` `$4/$0.20/$20`)\n")
            lines.append("| Period | Reqs | Fresh / Cache Read / Output Tok | Recorded Rates | Expected Rates | Recorded USD | Expected USD | Overestimate |")
            lines.append("|---|---:|---|---|---|---:|---:|---:|")
        for sp in report["carbon_date_split"]:
            rr = sp["recorded_rates_usd_per_1m"]
            er = sp["expected_rates_usd_per_1m"]
            ov = 0.0 if abs(sp["overestimate_usd"]) < 0.005 else sp["overestimate_usd"]
            ov_str = f"+${ov:.2f}" if ov > 0 else (f"-${abs(ov):.2f}" if ov < 0 else "$0.00")
            lines.append(
                f"| `{sp['period']}` | {sp['requests']:,} | "
                f"{sp['fresh_tokens']:,} / {sp['cache_read_tokens']:,} / {sp['output_tokens']:,} | "
                f"${rr['fresh']:.2f}/${rr['cache_read']:.2f}/${rr['output']:.2f} | "
                f"${er['fresh']:.2f}/${er['cache_read']:.2f}/${er['output']:.2f} | "
                f"${sp['recorded_total_usd']:.2f} | ${sp['expected_total_usd']:.2f} | "
                f"{ov_str} |"
            )
        cov = report.get("carbon_overestimate_summary")
        if cov:
            if zh:
                lines.append(
                    f"\n> **回溯定价高估提示**：CC Switch 对 `2026-12-01` 前的旧请求套用了涨价后 `$4/$0.20/$20` 单价，"
                    f"共高估 **`${cov['overestimate_total_usd']:.2f}`**（新输入 `+${cov['overestimate_input_usd']:.2f}` / "
                    f"缓存读 `+${cov['overestimate_cache_read_usd']:.2f}`）；扣减后 `{report['detail_app']}` 公开价折算合计 **`${cov['adjusted_detail_app_total_usd']:.2f}`**，"
                    f"新输入/缓存读费用比为 **`{cov['adjusted_detail_app_fresh_to_cache_ratio']}×`**。"
                )
            else:
                lines.append(
                    f"\n> **Retroactive Pricing Overestimate**: CC Switch applied post-Dec-1 `$4/$0.20/$20` rates to pre-Dec-1 requests, "
                    f"overestimating by **`${cov['overestimate_total_usd']:.2f}`** (`+${cov['overestimate_input_usd']:.2f}` fresh / "
                    f"`+${cov['overestimate_cache_read_usd']:.2f}` cache read); adjusted `{report['detail_app']}` estimate is "
                    f"**`${cov['adjusted_detail_app_total_usd']:.2f}`** (fresh/cache-read cost ratio **`{cov['adjusted_detail_app_fresh_to_cache_ratio']}×`**)."
                )

    if codex_stats and codex_stats.get("found"):
        if zh:
            lines.append("\n### Codex 工具文本输出长度分布（已排除图片；会话历史前文本）\n")
        else:
            lines.append("\n### Codex Tool Text-Output Length Distribution (Images Excluded; Pre-History-Truncation Text)\n")
        if zh:
            lines.append(
                f"- 扫描会话 `{codex_stats['sessions_scanned']}` 份 · 文本输出 `{codex_stats['tool_outputs']:,}` 条 · "
                f"已排除图片项 `{codex_stats['images_excluded']}` 条（`{codex_stats['image_bytes_excluded']:,}` 字节） · "
                f"含截断标记 `{codex_stats.get('truncation_markers_seen', 0)}` 条"
            )
            if codex_stats["tool_outputs"] > 0:
                lines.append(
                    f"- 字符分位数：`p50={codex_stats['p50_chars']:,}` · `p90={codex_stats['p90_chars']:,}` · "
                    f"`p95={codex_stats['p95_chars']:,}` · `p99={codex_stats['p99_chars']:,}` · `max={codex_stats['max_chars']:,}` "
                    f"（总文本 `{codex_stats['total_text_chars']:,}` 字符）"
                )
                lines.append(
                    f"- 超过 `8,000` 字符（约 2k token）：`{codex_stats['over_8k_chars_count']}` 次"
                    f"（占调用 `{codex_stats['over_8k_chars_pct_calls']}%`，占记录文本字符 `{codex_stats['over_8k_chars_share_pct']}%`）"
                )
                lines.append(
                    f"- 超过 `16,000` 字符（约 4k token）：`{codex_stats['over_16k_chars_count']}` 次"
                    f"（占调用 `{codex_stats['over_16k_chars_pct_calls']}%`，占记录文本字符 `{codex_stats['over_16k_chars_share_pct']}%`）"
                )
                lines.append(f"- **说明**：{codex_stats['note_zh']}")
        else:
            lines.append(
                f"- Sessions scanned: `{codex_stats['sessions_scanned']}` · Tool outputs: `{codex_stats['tool_outputs']:,}` · "
                f"Excluded images: `{codex_stats['images_excluded']}` (`{codex_stats['image_bytes_excluded']:,}` bytes) · "
                f"Truncation markers seen: `{codex_stats.get('truncation_markers_seen', 0)}`"
            )
            if codex_stats["tool_outputs"] > 0:
                lines.append(
                    f"- Char quantiles: `p50={codex_stats['p50_chars']:,}` · `p90={codex_stats['p90_chars']:,}` · "
                    f"`p95={codex_stats['p95_chars']:,}` · `p99={codex_stats['p99_chars']:,}` · `max={codex_stats['max_chars']:,}` "
                    f"(total `{codex_stats['total_text_chars']:,}` chars)"
                )
                lines.append(
                    f"- Over `8,000` chars (~2k tok): `{codex_stats['over_8k_chars_count']}` calls "
                    f"(`{codex_stats['over_8k_chars_pct_calls']}%` of calls, `{codex_stats['over_8k_chars_share_pct']}%` of logged text chars)"
                )
                lines.append(
                    f"- Over `16,000` chars (~4k tok): `{codex_stats['over_16k_chars_count']}` calls "
                    f"(`{codex_stats['over_16k_chars_pct_calls']}%` of calls, `{codex_stats['over_16k_chars_share_pct']}%` of logged text chars)"
                )
                lines.append(f"- **Note**: {codex_stats['note_en']}")

    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Read-only CC Switch telemetry baseline & Codex text-only tool-output analyzer"
    )
    ap.add_argument("--db", type=Path, default=DEFAULT_DB_PATH, help="Path to CC Switch SQLite database (opened read-only)")
    ap.add_argument("--days", type=int, default=30, help="Trailing window in days relative to latest DB record (default: 30)")
    ap.add_argument("--all-time", action="store_true", help="Include all rows in proxy_request_logs")
    ap.add_argument("--detail-app", default="agy", help="App type to expand per-model (default: agy)")
    ap.add_argument("--include-codex-output-stats", action="store_true", help="Also scan Codex session JSONLs for text-only tool output length stats (excludes images)")
    ap.add_argument("--codex-sessions-dir", type=Path, default=DEFAULT_CODEX_SESSIONS_DIR, help="Codex sessions directory")
    ap.add_argument("--lang", choices=["zh", "en"], default="zh")
    ap.add_argument("--json", action="store_true", dest="as_json")
    args = ap.parse_args()

    try:
        report = analyze_cc_switch_db(
            args.db,
            days=args.days,
            all_time=args.all_time,
            detail_app=args.detail_app,
        )
    except FileNotFoundError as exc:
        print(f"NOT_FOUND: {exc}", file=sys.stderr)
        return 1

    codex_stats = (
        analyze_codex_text_outputs(args.codex_sessions_dir)
        if args.include_codex_output_stats
        else None
    )

    if args.as_json:
        out = dict(report)
        if codex_stats is not None:
            out["codex_text_outputs"] = codex_stats
        print(json.dumps(out, indent=2, ensure_ascii=False))
        return 0

    print(render_markdown(report, codex_stats, args.lang))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
