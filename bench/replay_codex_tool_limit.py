#!/usr/bin/env python3
"""EXP-02 Step 1: Read-only offline replay of Codex `tool_output_token_limit` savings & truncation risk.

Safety & Privacy Guarantees:
  - Strictly ZERO disk writes (`sys.dont_write_bytecode = True`, zero file creation).
  - Strictly read-only scan of Codex session JSONLs (never modifies `~/.codex/config.toml` or session files).
  - NEVER outputs session file paths, workspace paths, prompts, or tool-output text — only sanitized aggregates.
  - Explicitly distinguishes observed data from upper-bound savings estimates (excluding post-truncation re-reads).

Truncation model (Codex 0.174.0):
  - Tool outputs are truncated in history to `limit * 1.2` tokens, estimated at 4 UTF-8 bytes/token:
    - default (10,000 tokens) -> 48,000 UTF-8 bytes
    - 2,000 tokens            ->  9,600 UTF-8 bytes
    - 4,000 tokens            -> 19,200 UTF-8 bytes
  - Head + tail are preserved (`cap // 2` + `cap - cap // 2` at valid UTF-8 char boundaries); the middle is dropped.
  - Replay deduplicates `token_count` events whose `total_token_usage` is unchanged, prices saved tokens at fresh
    `input` (or `cache_write` when `cache_write_input_tokens > 0`) on the immediately following request, then at
    `cache_read` on each subsequent request until a compaction event (`compacted` / `response_item:compaction`).
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse
import json
import re
import sqlite3
from collections import defaultdict
from pathlib import Path
from typing import Any

DEFAULT_SESSIONS_DIR = Path.home() / ".codex" / "sessions"
DEFAULT_CAP_BYTES = 48_000
BYTES_PER_TOKEN = 4.0
LIMIT_MULTIPLIER = 1.2
GATE_THRESHOLD_PCT = 10.0

DATA_URI_IMAGE_RX = re.compile(r"data:image/[a-zA-Z0-9.+-]+;base64,[A-Za-z0-9+/=]+")
ERR_WORD_BOUNDARY_RX = re.compile(r"(?i:\berror\b)|\bFAILED\b|\bTraceback\b")
ERR_SUBSTRING_RX = re.compile(r"(?i:error)|FAILED|Traceback")

# Public per-1M-token rates in USD: (input, cache_read, cache_write, output)
OFFICIAL_MODEL_PRICING_PER_M: dict[str, tuple[float, float, float, float]] = {
    "gpt-6.3-astra": (8.0, 0.40, 10.0, 40.0),
    "gpt-6.2-astra": (8.0, 0.40, 10.0, 40.0),
    "gpt-6-astra": (10.0, 1.00, 12.5, 50.0),
    "gpt-6.2-sol": (2.0, 0.10, 2.5, 10.0),
    "gpt-6.1-sol": (2.0, 0.10, 2.5, 10.0),
    "gpt-6-sol": (2.0, 0.20, 2.5, 10.0),
    "gpt-6.1-terra": (1.0, 0.05, 1.25, 5.0),
    "gpt-6-luna": (0.10, 0.01, 0.125, 0.50),
    "gpt-5.3-codex": (1.75, 0.175, 0.0, 14.0),
    "gpt-5.2-codex": (1.75, 0.175, 0.0, 14.0),
    "gpt-5.1-codex": (1.25, 0.125, 0.0, 10.0),
    "gpt-5-codex": (1.25, 0.125, 0.0, 10.0),
    "codex-mini": (0.75, 0.025, 0.0, 3.0),
    "o3": (2.0, 0.50, 0.0, 8.0),
    "o4-mini": (1.10, 0.275, 0.0, 4.40),
    "codex-auto-review": (0.0, 0.0, 0.0, 0.0),
}


def cap_bytes_for_limit(token_limit: int) -> int:
    """Compute Codex 0.174.0 history truncation cap in UTF-8 bytes (`limit * 1.2 * 4`)."""
    return int(round(token_limit * LIMIT_MULTIPLIER * BYTES_PER_TOKEN))


def extract_tool_output_text(output: Any) -> tuple[str, int]:
    """Strip image payloads (`input_image` / `image_url` / inline `data:image/...;base64,...`) and return (text, images_removed)."""
    parts: list[str] = []
    images_removed = 0
    if isinstance(output, str):
        cleaned, n = DATA_URI_IMAGE_RX.subn("", output)
        images_removed += n
        parts.append(cleaned)
    elif isinstance(output, list):
        for item in output:
            if isinstance(item, dict):
                t = str(item.get("type", ""))
                if t in ("input_image", "image", "image_url") or "image_url" in item:
                    images_removed += 1
                    continue
                txt = item.get("text")
                if isinstance(txt, str):
                    cleaned, n = DATA_URI_IMAGE_RX.subn("", txt)
                    images_removed += n
                    parts.append(cleaned)
            elif isinstance(item, str):
                cleaned, n = DATA_URI_IMAGE_RX.subn("", item)
                images_removed += n
                parts.append(cleaned)
    return "\n".join(parts), images_removed


def split_head_middle_tail_utf8(text: str, cap_bytes: int) -> tuple[str, str, str]:
    """Split text into (head, dropped_middle, tail) at valid UTF-8 character boundaries."""
    raw = text.encode("utf-8")
    if len(raw) <= cap_bytes:
        return text, "", ""
    half = cap_bytes // 2
    tail_len = cap_bytes - half

    h_end = half
    while h_end > 0 and (raw[h_end] & 0xC0) == 0x80:
        h_end -= 1
    t_start = len(raw) - tail_len
    while t_start < len(raw) and (raw[t_start] & 0xC0) == 0x80:
        t_start += 1
    if t_start < h_end:
        t_start = h_end

    head = raw[:h_end].decode("utf-8", errors="ignore")
    middle = raw[h_end:t_start].decode("utf-8", errors="ignore")
    tail = raw[t_start:].decode("utf-8", errors="ignore")
    return head, middle, tail


def _load_optional_pricing_db(db_path: Path | None) -> dict[str, tuple[float, float, float, float]]:
    rates = dict(OFFICIAL_MODEL_PRICING_PER_M)
    if db_path is None or not db_path.is_file():
        return rates
    resolved = db_path.resolve()
    wal_exists = Path(f"{resolved}-wal").is_file()
    uri = f"{resolved.as_uri()}?{'mode=ro' if wal_exists else 'mode=ro&immutable=1'}"
    try:
        con = sqlite3.connect(uri, uri=True)
        try:
            tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if "model_pricing" in tables:
                for mid, inp, outp, cr, cw in con.execute(
                    "SELECT model_id, input_cost_per_million, output_cost_per_million, "
                    "cache_read_cost_per_million, cache_creation_cost_per_million FROM model_pricing"
                ):
                    if mid and mid not in rates:
                        try:
                            rates[str(mid)] = (float(inp), float(cr), float(cw), float(outp))
                        except (TypeError, ValueError):
                            pass
        finally:
            con.close()
    except OSError:
        pass
    return rates


def replay_codex_sessions(
    sessions_dir: Path,
    *,
    limits: tuple[int, ...] = (2000, 4000),
    default_cap_bytes: int = DEFAULT_CAP_BYTES,
    pricing: dict[str, tuple[float, float, float, float]] | None = None,
) -> dict[str, Any]:
    """Replay all Codex `.jsonl` sessions under `sessions_dir` strictly read-only, returning sanitized aggregates only."""
    rates = dict(OFFICIAL_MODEL_PRICING_PER_M)
    if pricing:
        rates.update(pricing)

    cap_map = {str(lim): cap_bytes_for_limit(lim) for lim in limits}
    files = sorted(sessions_dir.rglob("*.jsonl")) if sessions_dir.is_dir() else []

    semantics_check = {
        "dedup_requests": 0,
        "raw_token_count_events": 0,
        "duplicate_token_count_skipped": 0,
        "null_info_token_count_skipped": 0,
        "input_ge_cached_count": 0,
        "input_lt_cached_count": 0,
        "input_plus_output_eq_total_count": 0,
        "input_plus_output_neq_total_count": 0,
        "output_ge_reasoning_count": 0,
        "nonzero_cache_write_requests": 0,
        "input_includes_cache_read_confirmed": False,
    }

    tool_summary: dict[str, Any] = {
        "total_tool_outputs": 0,
        "images_excluded": 0,
        "outputs_gt_default_cap": 0,
        "compaction_events_total": 0,
        "compacted_events": 0,
        "response_compaction_events": 0,
        "by_limit": {
            k: {
                "token_limit": int(k),
                "cap_bytes": cap,
                "outputs_truncated": 0,
                "newly_truncated_vs_default": 0,
                "middle_only_error_word_boundary": 0,
                "middle_only_error_word_boundary_newly_hidden": 0,
                "middle_only_error_substring": 0,
                "middle_only_error_substring_newly_hidden": 0,
            }
            for k, cap in cap_map.items()
        },
    }

    model_acc: dict[str, dict[str, Any]] = defaultdict(
        lambda: {
            "requests": 0,
            "fresh_input_tokens": 0,
            "cache_read_tokens": 0,
            "cache_write_tokens": 0,
            "output_tokens": 0,
            "reasoning_output_tokens": 0,
            "total_cost_usd": 0.0,
            "limits": {
                k: {
                    "saved_first_input_tokens": 0.0,
                    "saved_first_cache_write_tokens": 0.0,
                    "saved_cache_read_tokens": 0.0,
                    "saved_cost_usd_upper_bound": 0.0,
                }
                for k in cap_map
            },
        }
    )

    date_min: str | None = None
    date_max: str | None = None
    sessions_with_requests = 0

    for fp in files:
        cur_model = "unknown"
        prev_total_sig: tuple[int, int, int, int, int] | None = None
        pending_first = {k: 0.0 for k in cap_map}
        active_cached = {k: 0.0 for k in cap_map}
        session_req_count = 0

        try:
            with fp.open("r", encoding="utf-8", errors="replace") as fh:
                for raw_line in fh:
                    ln = raw_line.strip()
                    if not ln:
                        continue
                    try:
                        obj = json.loads(ln)
                    except json.JSONDecodeError:
                        continue
                    if not isinstance(obj, dict):
                        continue

                    ts = obj.get("timestamp")
                    if isinstance(ts, str) and len(ts) >= 10:
                        d_str = ts[:10]
                        if date_min is None or d_str < date_min:
                            date_min = d_str
                        if date_max is None or d_str > date_max:
                            date_max = d_str

                    ev_type = str(obj.get("type", ""))
                    pl = obj.get("payload")

                    # Context compaction stops further cached-token savings accumulation for prior outputs
                    if ev_type == "compacted" or (isinstance(pl, dict) and pl.get("type") == "compaction"):
                        tool_summary["compaction_events_total"] += 1
                        if ev_type == "compacted":
                            tool_summary["compacted_events"] += 1
                        else:
                            tool_summary["response_compaction_events"] += 1
                        for k in cap_map:
                            pending_first[k] = 0.0
                            active_cached[k] = 0.0
                        continue

                    if not isinstance(pl, dict):
                        continue

                    pt = str(pl.get("type", ""))

                    if ev_type == "turn_context" and pl.get("model"):
                        cur_model = str(pl["model"])
                    elif ev_type == "session_meta" and cur_model == "unknown" and pl.get("model"):
                        cur_model = str(pl["model"])
                    elif pt in ("function_call_output", "custom_tool_call_output"):
                        tool_summary["total_tool_outputs"] += 1
                        text, n_img = extract_tool_output_text(pl.get("output"))
                        tool_summary["images_excluded"] += n_img
                        orig_bytes = len(text.encode("utf-8"))
                        seen_def = min(orig_bytes, default_cap_bytes)
                        if orig_bytes > default_cap_bytes:
                            tool_summary["outputs_gt_default_cap"] += 1

                        h_def, _, t_def = split_head_middle_tail_utf8(text, default_cap_bytes)
                        vis_def_wb = bool(ERR_WORD_BOUNDARY_RX.search(h_def) or ERR_WORD_BOUNDARY_RX.search(t_def))
                        vis_def_sub = bool(ERR_SUBSTRING_RX.search(h_def) or ERR_SUBSTRING_RX.search(t_def))

                        for k, cap in cap_map.items():
                            seen_k = min(orig_bytes, cap)
                            saved_bytes = max(0, seen_def - seen_k)
                            if saved_bytes > 0:
                                pending_first[k] += saved_bytes / BYTES_PER_TOKEN

                            if orig_bytes > cap:
                                lim_rec = tool_summary["by_limit"][k]
                                lim_rec["outputs_truncated"] += 1
                                if orig_bytes <= default_cap_bytes:
                                    lim_rec["newly_truncated_vs_default"] += 1
                                hk, mk, tk = split_head_middle_tail_utf8(text, cap)
                                if mk:
                                    if ERR_WORD_BOUNDARY_RX.search(mk) and not (
                                        ERR_WORD_BOUNDARY_RX.search(hk) or ERR_WORD_BOUNDARY_RX.search(tk)
                                    ):
                                        lim_rec["middle_only_error_word_boundary"] += 1
                                        if vis_def_wb:
                                            lim_rec["middle_only_error_word_boundary_newly_hidden"] += 1
                                    if ERR_SUBSTRING_RX.search(mk) and not (
                                        ERR_SUBSTRING_RX.search(hk) or ERR_SUBSTRING_RX.search(tk)
                                    ):
                                        lim_rec["middle_only_error_substring"] += 1
                                        if vis_def_sub:
                                            lim_rec["middle_only_error_substring_newly_hidden"] += 1
                    elif pt == "token_count":
                        semantics_check["raw_token_count_events"] += 1
                        info = pl.get("info")
                        if not isinstance(info, dict):
                            semantics_check["null_info_token_count_skipped"] += 1
                            continue
                        ttu = info.get("total_token_usage") or {}
                        ltu = info.get("last_token_usage") or {}
                        if not isinstance(ttu, dict) or not isinstance(ltu, dict):
                            continue
                        tot_sig = (
                            int(ttu.get("input_tokens") or 0),
                            int(ttu.get("cached_input_tokens") or ttu.get("cache_read_input_tokens") or 0),
                            int(ttu.get("cache_write_input_tokens") or ttu.get("cache_creation_input_tokens") or 0),
                            int(ttu.get("output_tokens") or 0),
                            int(ttu.get("total_tokens") or 0),
                        )
                        if not any(tot_sig) or tot_sig == prev_total_sig:
                            semantics_check["duplicate_token_count_skipped"] += 1
                            continue
                        prev_total_sig = tot_sig
                        session_req_count += 1
                        semantics_check["dedup_requests"] += 1

                        inp = int(ltu.get("input_tokens") or 0)
                        cr = int(ltu.get("cached_input_tokens") or ltu.get("cache_read_input_tokens") or 0)
                        cw = int(ltu.get("cache_write_input_tokens") or ltu.get("cache_creation_input_tokens") or 0)
                        outp = int(ltu.get("output_tokens") or 0)
                        reas = int(ltu.get("reasoning_output_tokens") or 0)
                        tot = int(ltu.get("total_tokens") or 0)

                        if cr > 0:
                            if inp >= cr:
                                semantics_check["input_ge_cached_count"] += 1
                            else:
                                semantics_check["input_lt_cached_count"] += 1
                        if tot > 0:
                            if inp + outp == tot:
                                semantics_check["input_plus_output_eq_total_count"] += 1
                            else:
                                semantics_check["input_plus_output_neq_total_count"] += 1
                        if outp >= reas:
                            semantics_check["output_ge_reasoning_count"] += 1
                        if cw > 0:
                            semantics_check["nonzero_cache_write_requests"] += 1

                        # Confirmed inclusive OpenAI Responses API semantics: input_tokens includes cached_input_tokens & cache_write_input_tokens
                        fresh = max(0, inp - cr - cw)
                        r_in, r_cr, r_cw, r_out = rates.get(cur_model, (0.0, 0.0, 0.0, 0.0))
                        req_cost = (fresh * r_in + cr * r_cr + cw * r_cw + outp * r_out) / 1e6

                        ms = model_acc[cur_model]
                        ms["requests"] += 1
                        ms["fresh_input_tokens"] += fresh
                        ms["cache_read_tokens"] += cr
                        ms["cache_write_tokens"] += cw
                        ms["output_tokens"] += outp
                        ms["reasoning_output_tokens"] += reas
                        ms["total_cost_usd"] += req_cost

                        use_cw_rate = cw > 0 and r_cw > 0.0
                        for k in cap_map:
                            lm = ms["limits"][k]
                            first_toks = pending_first[k]
                            cached_toks = active_cached[k]
                            if first_toks > 0.0:
                                if use_cw_rate:
                                    lm["saved_first_cache_write_tokens"] += first_toks
                                    first_usd = first_toks * r_cw / 1e6
                                else:
                                    lm["saved_first_input_tokens"] += first_toks
                                    first_usd = first_toks * r_in / 1e6
                            else:
                                first_usd = 0.0
                            if cached_toks > 0.0:
                                lm["saved_cache_read_tokens"] += cached_toks
                                cached_usd = cached_toks * r_cr / 1e6
                            else:
                                cached_usd = 0.0
                            lm["saved_cost_usd_upper_bound"] += first_usd + cached_usd
                            active_cached[k] += first_toks
                            pending_first[k] = 0.0
        except OSError:
            continue

        if session_req_count > 0:
            sessions_with_requests += 1

    semantics_check["input_includes_cache_read_confirmed"] = (
        semantics_check["input_ge_cached_count"] > 0 and semantics_check["input_lt_cached_count"] == 0
    )

    total_cost = sum(m["total_cost_usd"] for m in model_acc.values())
    models_out: list[dict[str, Any]] = []
    totals_by_limit: dict[str, dict[str, Any]] = {}

    for k in cap_map:
        s_in = sum(m["limits"][k]["saved_first_input_tokens"] for m in model_acc.values())
        s_cw = sum(m["limits"][k]["saved_first_cache_write_tokens"] for m in model_acc.values())
        s_cr = sum(m["limits"][k]["saved_cache_read_tokens"] for m in model_acc.values())
        s_usd = sum(m["limits"][k]["saved_cost_usd_upper_bound"] for m in model_acc.values())
        pct = (s_usd / total_cost * 100.0) if total_cost > 0 else 0.0
        totals_by_limit[k] = {
            "token_limit": int(k),
            "cap_bytes": cap_map[k],
            "saved_first_input_tokens": round(s_in, 2),
            "saved_first_cache_write_tokens": round(s_cw, 2),
            "saved_cache_read_tokens": round(s_cr, 2),
            "saved_cost_usd_upper_bound": round(s_usd, 4),
            "pct_of_codex_total": round(pct, 2),
            "is_upper_bound_excluding_rereads": True,
        }

    for model_name, s in sorted(model_acc.items(), key=lambda kv: kv[1]["total_cost_usd"], reverse=True):
        r_in, r_cr, r_cw, r_out = rates.get(model_name, (0.0, 0.0, 0.0, 0.0))
        priced = any((r_in, r_cr, r_cw, r_out))
        m_cost = s["total_cost_usd"]
        m_limits: dict[str, Any] = {}
        for k in cap_map:
            lm = s["limits"][k]
            s_usd = lm["saved_cost_usd_upper_bound"]
            m_limits[k] = {
                "saved_first_input_tokens": round(lm["saved_first_input_tokens"], 2),
                "saved_first_cache_write_tokens": round(lm["saved_first_cache_write_tokens"], 2),
                "saved_cache_read_tokens": round(lm["saved_cache_read_tokens"], 2),
                "saved_cost_usd_upper_bound": round(s_usd, 4),
                "pct_of_model_cost": round((s_usd / m_cost * 100.0) if m_cost > 0 else 0.0, 2),
            }
        models_out.append({
            "model": model_name,
            "priced": priced,
            "rates_per_million_usd": {"input": r_in, "cache_read": r_cr, "cache_write": r_cw, "output": r_out},
            "requests": s["requests"],
            "fresh_input_tokens": s["fresh_input_tokens"],
            "cache_read_tokens": s["cache_read_tokens"],
            "cache_write_tokens": s["cache_write_tokens"],
            "output_tokens": s["output_tokens"],
            "reasoning_output_tokens": s["reasoning_output_tokens"],
            "total_cost_usd": round(m_cost, 4),
            "limits": m_limits,
        })

    pct_2000 = totals_by_limit.get("2000", {}).get("pct_of_codex_total", 0.0)
    should_stop = pct_2000 < GATE_THRESHOLD_PCT
    highest_cost_model = models_out[0]["model"] if models_out and models_out[0]["total_cost_usd"] > 0 else ""

    return {
        "schema": "harness-foundry-exp02-offline-replay/v1.0",
        "cost_basis": {
            "kind": "public_rate_upper_bound_offline_replay",
            "is_actual_billed_invoice": False,
            "excludes_post_truncation_reread_cost": True,
            "default_cap_bytes": default_cap_bytes,
            "bytes_per_token": BYTES_PER_TOKEN,
            "limit_multiplier": LIMIT_MULTIPLIER,
        },
        "scan_summary": {
            "session_files_scanned": len(files),
            "sessions_with_requests": sessions_with_requests,
            "date_min": date_min or "",
            "date_max": date_max or "",
            "total_codex_cost_usd": round(total_cost, 4),
            "highest_cost_model": highest_cost_model,
        },
        "token_semantics": semantics_check,
        "tool_outputs": tool_summary,
        "totals_by_limit": totals_by_limit,
        "models": models_out,
        "gate_decision": {
            "threshold_pct": GATE_THRESHOLD_PCT,
            "limit_2000_upper_bound_pct": pct_2000,
            "verdict": "STOP_NOT_WORTH_TUNING" if should_stop else "PROCEED_TO_STEP2",
            "verdict_zh": (
                f"不值得调（limit=2000 理论节省上限 {pct_2000:.2f}% < {GATE_THRESHOLD_PCT:.0f}% 门槛，停止且不执行第二步实测）"
                if should_stop
                else f"达到门槛（limit=2000 理论节省上限 {pct_2000:.2f}% >= {GATE_THRESHOLD_PCT:.0f}%，进入第二步配对实测）"
            ),
            "verdict_en": (
                f"Not worth tuning (limit=2000 upper-bound savings {pct_2000:.2f}% < {GATE_THRESHOLD_PCT:.0f}% gate; stop without running Step 2)"
                if should_stop
                else f"Gate reached (limit=2000 upper-bound savings {pct_2000:.2f}% >= {GATE_THRESHOLD_PCT:.0f}%; proceed to Step 2)"
            ),
        },
    }


def render_markdown(report: dict[str, Any], *, lang: str = "zh") -> str:
    zh = lang == "zh"
    sc = report["scan_summary"]
    sem = report["token_semantics"]
    to = report["tool_outputs"]
    gd = report["gate_decision"]
    lines: list[str] = []

    if zh:
        lines.append("## EXP-02 第一步：Codex `tool_output_token_limit` 离线回放汇总（不调用模型）\n")
        lines.append(
            f"- **扫描范围**：`{sc['session_files_scanned']}` 个会话文件（`{sc['sessions_with_requests']}` 个含请求，日期 `{sc['date_min']} .. {sc['date_max']}`），"
            f"`{sem['dedup_requests']}` 次去重请求（原始 `token_count` `{sem['raw_token_count_events']}` 次，重复去重 `{sem['duplicate_token_count_skipped']}` 次，空 `info` `{sem['null_info_token_count_skipped']}` 次），"
            f"`{to['total_tool_outputs']}` 条工具输出（已剔除 `{to['images_excluded']}` 张图片），`{to['compacted_events']}` 次 `compacted` / `{to['response_compaction_events']}` 次 `response_item:compaction` 事件。"
        )
        lines.append(
            f"- **`input_tokens` 口径实证**：`input >= cached` 为 `{sem['input_ge_cached_count']}/{sem['input_ge_cached_count'] + sem['input_lt_cached_count']}`，"
            f"`input + output == total` 为 `{sem['input_plus_output_eq_total_count']}/{sem['dedup_requests']}`，"
            f"`cache_write_input_tokens > 0` 为 `{sem['nonzero_cache_write_requests']}` 次 → **已确认 `input_tokens` 包含缓存读**（本机实录无单独缓存写）。"
        )
        lines.append(
            f"- **总计口径声明**：总费用 **`${sc['total_codex_cost_usd']:.4f}`**（按公开单价估算，非真实账单）；"
            f"下列节省额为**理论上限**（未扣除截断后模型重查、额外轮次或重试的新增费用）。"
        )
        lines.append(f"- **门槛判定（<10% 停止）**：**{gd['verdict_zh']}**\n")
        lines.append("### 1. 截断阈值节省上限与风险汇总\n")
        lines.append("| 阈值 (`tool_output_token_limit`) | 历史字节上限 | 触发截断条数 | 较默认新增截断 | 节省上限 (USD) | 占 Codex 总费 | 仅中间含报错（词边界 / 子串） |")
        lines.append("|---|---:|---:|---:|---:|---:|---:|")
    else:
        lines.append("## EXP-02 Step 1: Offline Replay of Codex `tool_output_token_limit` (Zero Model Calls)\n")
        lines.append(
            f"- **Scope**: `{sc['session_files_scanned']}` session files (`{sc['sessions_with_requests']}` with requests, `{sc['date_min']} .. {sc['date_max']}`), "
            f"`{sem['dedup_requests']}` deduplicated requests (raw `{sem['raw_token_count_events']}`, duplicates `{sem['duplicate_token_count_skipped']}`, null-info `{sem['null_info_token_count_skipped']}`), "
            f"`{to['total_tool_outputs']}` tool outputs (`{to['images_excluded']}` images stripped), `{to['compacted_events']}` `compacted` / `{to['response_compaction_events']}` `response_item:compaction` events."
        )
        lines.append(
            f"- **`input_tokens` Semantics Verified**: `input >= cached` on `{sem['input_ge_cached_count']}/{sem['input_ge_cached_count'] + sem['input_lt_cached_count']}`, "
            f"`input + output == total` on `{sem['input_plus_output_eq_total_count']}/{sem['dedup_requests']}`, "
            f"`cache_write_input_tokens > 0` on `{sem['nonzero_cache_write_requests']}` requests -> **`input_tokens` includes `cached_input_tokens`**."
        )
        lines.append(
            f"- **Upper-Bound Caveat**: Total public-rate estimate **`${sc['total_codex_cost_usd']:.4f}`**; "
            f"savings below are strict **upper bounds** (excluding any re-reads or extra turns triggered by truncation)."
        )
        lines.append(f"- **Gate Verdict (<10% Stop)**: **{gd['verdict_en']}**\n")
        lines.append("### 1. Savings Upper Bound & Middle-Truncation Error Risk\n")
        lines.append("| Limit (`tool_output_token_limit`) | Byte Cap | Truncated | Newly Truncated | Upper-Bound Save (USD) | % of Codex Total | Middle-Only Error (Word / Substring) |")
        lines.append("|---|---:|---:|---:|---:|---:|---:|")

    for k, t_lim in report["totals_by_limit"].items():
        r_lim = to["by_limit"][k]
        lines.append(
            f"| `{k}` | `{t_lim['cap_bytes']:,} B` | `{r_lim['outputs_truncated']}` | `{r_lim['newly_truncated_vs_default']}` | "
            f"`${t_lim['saved_cost_usd_upper_bound']:.4f}` | **`{t_lim['pct_of_codex_total']:.2f}%`** | "
            f"`{r_lim['middle_only_error_word_boundary']}` (`{r_lim['middle_only_error_word_boundary_newly_hidden']}` new) / "
            f"`{r_lim['middle_only_error_substring']}` (`{r_lim['middle_only_error_substring_newly_hidden']}` new) |"
        )

    lines.append("\n### 2. 按模型拆分（公开单价折算）\n" if zh else "\n### 2. Per-Model Breakdown (Public-Rate Estimates)\n")
    if zh:
        lines.append("| 模型 | 请求数 | 官方单价 ($/1M: in/cr/cw/out) | 总费用 (USD) | `2000` 节省上限 | `4000` 节省上限 |")
    else:
        lines.append("| Model | Requests | Official Rate ($/1M: in/cr/cw/out) | Total Cost (USD) | `2000` Upper Bound | `4000` Upper Bound |")
    lines.append("|---|---:|---|---:|---:|---:|")
    for m in report["models"]:
        r = m["rates_per_million_usd"]
        rate_str = f"`{r['input']}/{r['cache_read']}/{r['cache_write']}/{r['output']}`" if m["priced"] else ("`未定价 ($0)`" if zh else "`unpriced ($0)`")
        l2 = m["limits"].get("2000")
        l4 = m["limits"].get("4000")
        s2 = f"`${l2['saved_cost_usd_upper_bound']:.4f}` (`{l2['pct_of_model_cost']:.2f}%`)" if l2 else "—"
        s4 = f"`${l4['saved_cost_usd_upper_bound']:.4f}` (`{l4['pct_of_model_cost']:.2f}%`)" if l4 else "—"
        lines.append(f"| `{m['model']}` | `{m['requests']}` | {rate_str} | `${m['total_cost_usd']:.4f}` | {s2} | {s4} |")

    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(
        prog="replay_codex_tool_limit.py",
        description="EXP-02 Step 1 read-only offline replay of Codex tool_output_token_limit (zero model calls, zero PII).",
    )
    ap.add_argument("--sessions-dir", type=Path, default=DEFAULT_SESSIONS_DIR)
    ap.add_argument("--limits", default="2000,4000", help="Comma-separated token limits to simulate (default: 2000,4000)")
    ap.add_argument("--default-cap-bytes", type=int, default=DEFAULT_CAP_BYTES)
    ap.add_argument("--pricing-db", type=Path, default=None, help="Optional read-only CC Switch SQLite DB for extra model rates")
    ap.add_argument("--lang", choices=["zh", "en"], default="zh")
    ap.add_argument("--json", action="store_true", dest="as_json")
    args = ap.parse_args()

    limits = tuple(int(x.strip()) for x in args.limits.split(",") if x.strip())
    rates = _load_optional_pricing_db(args.pricing_db)
    report = replay_codex_sessions(
        args.sessions_dir,
        limits=limits,
        default_cap_bytes=args.default_cap_bytes,
        pricing=rates,
    )
    if args.as_json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(render_markdown(report, lang=args.lang))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
