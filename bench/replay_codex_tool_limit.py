#!/usr/bin/env python3
"""EXP-02 Step 1: Read-only offline replay of Codex `tool_output_token_limit` savings & truncation risk.

Safety & Privacy Guarantees:
  - Strictly ZERO disk writes (`sys.dont_write_bytecode = True`, zero file creation).
  - Strictly read-only scan of `~/.codex/sessions` and `~/.codex/archived_sessions` (both `.jsonl` and `.jsonl.zst`).
  - NEVER modifies `~/.codex/config.toml` or session files; NEVER outputs session file paths, prompts, or tool output text.
  - Explicitly distinguishes observed records from upper-bound savings estimates (excluding post-truncation re-reads).

Replay Pricing Model (Codex 0.174.0 verified event order):
  - In Codex 0.174.0 session logs, tool outputs (`function_call_output` / `custom_tool_call_output`) appear BEFORE the
    `token_count` event of the request that emitted the tool call; therefore, a tool output affects billing starting on
    the *subsequent* request, NOT the immediately following `token_count`.
  - Each tool output records its anchor position `pos = input_tokens` of the immediately following deduplicated `token_count`.
  - On every subsequent deduplicated request:
      * if `cached_input_tokens > pos`: saved tokens are priced at `cache_read` rate;
      * else (`cached_input_tokens <= pos`, including first read and cache-miss turns with `cached = 0`):
        saved tokens are priced at `cache_write` rate (when `cache_write_input_tokens > 0` and model has a `cache_write`
        rate) or fresh `input` rate.
  - Any compaction event (`compacted` / `response_item:compaction`) clears all pending and anchored outputs.
  - Primary estimate uses 4 UTF-8 bytes/token (`default 48,000 B`, `2000 -> 9,600 B`, `4000 -> 19,200 B`);
    also reports 3 UTF-8 bytes/token sensitivity (both fixed Codex byte caps and 3-byte-scaled caps).
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse
import json
import re
import shutil
import sqlite3
import subprocess
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

DEFAULT_SESSIONS_DIR = Path.home() / ".codex" / "sessions"
DEFAULT_ARCHIVED_SESSIONS_DIR = Path.home() / ".codex" / "archived_sessions"
DEFAULT_CC_SWITCH_DB = Path.home() / ".cc-switch" / "cc-switch.db"

DEFAULT_CAP_BYTES = 48_000
BYTES_PER_TOKEN = 4.0
SENSITIVITY_BYTES_PER_TOKEN = 3.0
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


def cap_bytes_for_limit(token_limit: int, *, bytes_per_token: float = BYTES_PER_TOKEN) -> int:
    """Compute Codex 0.174.0 history truncation cap in UTF-8 bytes (`limit * 1.2 * bytes_per_token`)."""
    return int(round(token_limit * LIMIT_MULTIPLIER * bytes_per_token))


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


def _sqlite_readonly_uri(db_path: Path) -> str:
    resolved = db_path.resolve()
    wal_exists = Path(f"{resolved}-wal").is_file()
    return f"{resolved.as_uri()}?{'mode=ro' if wal_exists else 'mode=ro&immutable=1'}"


def _read_session_lines(fp: Path) -> tuple[list[str] | None, str]:
    """Read lines from `.jsonl` or `.jsonl.zst` strictly read-only. Returns (lines, error_reason)."""
    if not fp.name.endswith(".jsonl.zst"):
        try:
            with fp.open("r", encoding="utf-8", errors="replace") as fh:
                return fh.readlines(), ""
        except OSError as exc:
            return None, f"io_error:{type(exc).__name__}"

    # 1. Python 3.14+ stdlib compression.zstd
    try:
        from compression import zstd as stdlib_zstd  # type: ignore[import-not-found]

        try:
            with stdlib_zstd.open(fp, "rt", encoding="utf-8", errors="replace") as fh:
                return fh.readlines(), ""
        except Exception as exc:
            return None, f"zstd_decode_error:{type(exc).__name__}"
    except ImportError:
        pass

    # 2. Optional third-party zstandard
    try:
        import io
        import zstandard  # type: ignore[import-not-found]

        try:
            dctx = zstandard.ZstdDecompressor()
            with fp.open("rb") as raw_fh, dctx.stream_reader(raw_fh) as reader:
                txt_fh = io.TextIOWrapper(reader, encoding="utf-8", errors="replace")
                return txt_fh.readlines(), ""
        except Exception as exc:
            return None, f"zstd_decode_error:{type(exc).__name__}"
    except ImportError:
        pass

    # 3. External `zstd` CLI if present on PATH
    zstd_bin = shutil.which("zstd")
    if zstd_bin:
        try:
            proc = subprocess.run(
                [zstd_bin, "-dc", "--", str(fp)],
                capture_output=True,
                timeout=30,
            )
            if proc.returncode == 0:
                return proc.stdout.decode("utf-8", errors="replace").splitlines(keepends=True), ""
            return None, f"zstd_cli_rc_{proc.returncode}"
        except Exception as exc:
            return None, f"zstd_cli_error:{type(exc).__name__}"

    return None, "no_zstd_decoder_available"


def _iter_session_files(sessions_dir: Path, archived_sessions_dir: Path | None) -> tuple[list[Path], dict[str, int]]:
    """Collect `.jsonl` and `.jsonl.zst` files across sessions & archived_sessions (uncompressed first)."""
    files: list[Path] = []
    counts = {
        "sessions_jsonl": 0,
        "sessions_zst": 0,
        "archived_jsonl": 0,
        "archived_zst": 0,
    }
    if sessions_dir.is_dir():
        sj = sorted(sessions_dir.rglob("*.jsonl"))
        sz = sorted(sessions_dir.rglob("*.jsonl.zst"))
        counts["sessions_jsonl"] = len(sj)
        counts["sessions_zst"] = len(sz)
        files.extend(sj)
        files.extend(sz)
    if archived_sessions_dir is not None and archived_sessions_dir.is_dir():
        try:
            same_dir = sessions_dir.is_dir() and archived_sessions_dir.resolve() == sessions_dir.resolve()
        except OSError:
            same_dir = False
        if not same_dir:
            aj = sorted(archived_sessions_dir.rglob("*.jsonl"))
            az = sorted(archived_sessions_dir.rglob("*.jsonl.zst"))
            counts["archived_jsonl"] = len(aj)
            counts["archived_zst"] = len(az)
            files.extend(aj)
            files.extend(az)
    return files, counts


def _load_optional_pricing_db(db_path: Path | None) -> dict[str, tuple[float, float, float, float]]:
    rates = dict(OFFICIAL_MODEL_PRICING_PER_M)
    if db_path is None or not db_path.is_file():
        return rates
    try:
        con = sqlite3.connect(_sqlite_readonly_uri(db_path), uri=True)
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


def _cross_check_cc_switch(
    db_path: Path | None,
    *,
    seen_session_ids: set[str],
    scanned_requests_by_epoch: list[tuple[int | None, str, float]],
    scan_min_ep: int | None,
    scan_max_ep: int | None,
) -> dict[str, Any] | None:
    """Compare scanned local Codex sessions against CC Switch `proxy_request_logs` (`app_type='codex'`) read-only."""
    if db_path is None or not db_path.is_file():
        return None
    try:
        con = sqlite3.connect(_sqlite_readonly_uri(db_path), uri=True)
        try:
            cur = con.cursor()
            tables = {r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if "proxy_request_logs" not in tables:
                return None
            all_row = cur.execute(
                """
                SELECT COUNT(*), COUNT(DISTINCT session_id), MIN(created_at), MAX(created_at),
                       SUM(COALESCE(total_cost_usd, 0.0))
                FROM proxy_request_logs
                WHERE app_type = 'codex'
                """
            ).fetchone()
            if not all_row or not all_row[0]:
                return None
            cc_all_reqs, cc_all_sess, cc_min_ep, cc_max_ep, cc_all_cost = (
                int(all_row[0]),
                int(all_row[1] or 0),
                int(all_row[2]),
                int(all_row[3]),
                float(all_row[4] or 0.0),
            )
            cc_sids = {
                str(r[0])
                for r in cur.execute(
                    "SELECT DISTINCT session_id FROM proxy_request_logs "
                    "WHERE app_type = 'codex' AND session_id IS NOT NULL AND session_id != ''"
                )
            }
            if scan_min_ep is not None and scan_max_ep is not None:
                same_scan_row = cur.execute(
                    """
                    SELECT COUNT(*), COUNT(DISTINCT session_id), SUM(COALESCE(total_cost_usd, 0.0))
                    FROM proxy_request_logs
                    WHERE app_type = 'codex' AND created_at >= ? AND created_at <= ?
                    """,
                    (scan_min_ep, scan_max_ep),
                ).fetchone()
                cc_in_scan_reqs = int(same_scan_row[0] or 0)
                cc_in_scan_sess = int(same_scan_row[1] or 0)
                cc_in_scan_cost = float(same_scan_row[2] or 0.0)
            else:
                cc_in_scan_reqs, cc_in_scan_sess, cc_in_scan_cost = cc_all_reqs, cc_all_sess, cc_all_cost
        finally:
            con.close()
    except OSError:
        return None

    # Compare scanned sessions inside CC Switch's exact recorded time window [cc_min_ep, cc_max_ep]
    local_in_cc_win_reqs = 0
    local_in_cc_win_cost = 0.0
    local_in_cc_win_sids: set[str] = set()
    matched_sid_reqs = 0
    matched_sid_cost = 0.0
    for ep, sid, cost in scanned_requests_by_epoch:
        if sid in cc_sids:
            matched_sid_reqs += 1
            matched_sid_cost += cost
        if ep is not None and cc_min_ep <= ep <= cc_max_ep:
            local_in_cc_win_reqs += 1
            local_in_cc_win_cost += cost
            local_in_cc_win_sids.add(sid)

    overlap_sids = seen_session_ids & cc_sids
    sid_cov_pct = (len(overlap_sids) / len(cc_sids) * 100.0) if cc_sids else 0.0
    win_req_cov_pct = (local_in_cc_win_reqs / cc_all_reqs * 100.0) if cc_all_reqs else 0.0
    win_cost_cov_pct = (local_in_cc_win_cost / cc_all_cost * 100.0) if cc_all_cost else 0.0

    return {
        "cc_switch_window_min_utc": datetime.fromtimestamp(cc_min_ep, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "cc_switch_window_max_utc": datetime.fromtimestamp(cc_max_ep, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "cc_switch_codex_requests": cc_all_reqs,
        "cc_switch_codex_sessions": cc_all_sess,
        "cc_switch_codex_cost_usd": round(cc_all_cost, 4),
        "cc_switch_in_scan_window_requests": cc_in_scan_reqs,
        "cc_switch_in_scan_window_sessions": cc_in_scan_sess,
        "cc_switch_in_scan_window_cost_usd": round(cc_in_scan_cost, 4),
        "local_in_cc_window_requests": local_in_cc_win_reqs,
        "local_in_cc_window_sessions": len(local_in_cc_win_sids),
        "local_in_cc_window_cost_usd": round(local_in_cc_win_cost, 4),
        "session_id_overlap_count": len(overlap_sids),
        "session_id_overlap_total": len(cc_sids),
        "session_id_coverage_pct": round(sid_cov_pct, 2),
        "matched_cc_sessions_local_requests": matched_sid_reqs,
        "matched_cc_sessions_local_cost_usd": round(matched_sid_cost, 4),
        "cc_window_request_coverage_pct": round(win_req_cov_pct, 2),
        "cc_window_cost_coverage_pct": round(win_cost_cov_pct, 2),
    }


def replay_codex_sessions(
    sessions_dir: Path,
    *,
    archived_sessions_dir: Path | None = None,
    limits: tuple[int, ...] = (2000, 4000),
    default_cap_bytes: int = DEFAULT_CAP_BYTES,
    pricing: dict[str, tuple[float, float, float, float]] | None = None,
    cc_switch_db: Path | None = None,
) -> dict[str, Any]:
    """Replay Codex `.jsonl` and `.jsonl.zst` sessions across sessions + archived_sessions strictly read-only."""
    rates = dict(OFFICIAL_MODEL_PRICING_PER_M)
    if pricing:
        rates.update(pricing)

    cap_map_4b = {str(lim): cap_bytes_for_limit(lim, bytes_per_token=BYTES_PER_TOKEN) for lim in limits}
    cap_map_3b_scaled = {str(lim): cap_bytes_for_limit(lim, bytes_per_token=SENSITIVITY_BYTES_PER_TOKEN) for lim in limits}
    default_cap_3b_scaled = int(round((default_cap_bytes / BYTES_PER_TOKEN) * SENSITIVITY_BYTES_PER_TOKEN))

    files, file_counts = _iter_session_files(sessions_dir, archived_sessions_dir)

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
            for k, cap in cap_map_4b.items()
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
                    "saved_fresh_input_tokens_4b": 0.0,
                    "saved_cache_write_tokens_4b": 0.0,
                    "saved_cache_read_tokens_4b": 0.0,
                    "saved_cost_usd_4b": 0.0,
                    "saved_cost_usd_3b_same_cap": 0.0,
                    "saved_cost_usd_3b_scaled_cap": 0.0,
                }
                for k in cap_map_4b
            },
        }
    )

    seen_session_ids: set[str] = set()
    duplicate_sessions_skipped = 0
    zst_files_decompressed = 0
    zst_decompress_failed_files = 0
    zst_fail_reasons: dict[str, int] = defaultdict(int)
    non_zst_read_failed_files = 0
    unique_sessions_scanned = 0
    sessions_with_requests = 0

    min_ep: int | None = None
    max_ep: int | None = None
    date_min: str | None = None
    date_max: str | None = None
    scanned_requests_by_epoch: list[tuple[int | None, str, float]] = []

    # Optional before/after 2026-12-07 time-window split (note: primary model mix also shifted concurrently)
    dec7_ep = int(datetime(2026, 12, 7, 0, 0, 0, tzinfo=timezone.utc).timestamp())
    period_split = {
        "pre_2026_12_07": {"requests": 0, "cost_usd": 0.0, "save_2000_4b_usd": 0.0, "save_2000_3b_usd": 0.0},
        "post_2026_12_07": {"requests": 0, "cost_usd": 0.0, "save_2000_4b_usd": 0.0, "save_2000_3b_usd": 0.0},
    }

    for fp in files:
        is_zst = fp.name.endswith(".jsonl.zst")
        lines, err = _read_session_lines(fp)
        if lines is None:
            if is_zst:
                zst_decompress_failed_files += 1
                zst_fail_reasons[err or "unknown"] += 1
            else:
                non_zst_read_failed_files += 1
            continue
        if is_zst:
            zst_files_decompressed += 1

        objs: list[dict[str, Any]] = []
        sid: str | None = None
        for raw_line in lines:
            ln = raw_line.strip()
            if not ln:
                continue
            try:
                obj = json.loads(ln)
            except json.JSONDecodeError:
                continue
            if isinstance(obj, dict):
                objs.append(obj)
                if sid is None and obj.get("type") == "session_meta":
                    pl_m = obj.get("payload")
                    if isinstance(pl_m, dict) and pl_m.get("id"):
                        sid = str(pl_m["id"])

        if not sid:
            stem = fp.name
            if stem.endswith(".jsonl.zst"):
                stem = stem[:-10]
            elif stem.endswith(".jsonl"):
                stem = stem[:-6]
            sid = stem

        if sid in seen_session_ids:
            duplicate_sessions_skipped += 1
            continue
        seen_session_ids.add(sid)
        unique_sessions_scanned += 1

        cur_model = "unknown"
        prev_total_sig: tuple[int, int, int, int, int] | None = None
        # Tool outputs emitted before the current request's token_count; anchored at `pos = inp` once token_count arrives
        unanchored: list[dict[str, tuple[int, int]]] = []
        # Anchored outputs: list of (pos_input_tokens, {limit_k: (saved_bytes_4b_cap, saved_bytes_3b_scaled_cap)})
        anchored: list[tuple[int, dict[str, tuple[int, int]]]] = []
        session_req_count = 0

        for obj in objs:
            ts = obj.get("timestamp")
            ep: int | None = None
            if isinstance(ts, str):
                if len(ts) >= 10:
                    d_str = ts[:10]
                    if date_min is None or d_str < date_min:
                        date_min = d_str
                    if date_max is None or d_str > date_max:
                        date_max = d_str
                try:
                    ep = int(datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp())
                    if min_ep is None or ep < min_ep:
                        min_ep = ep
                    if max_ep is None or ep > max_ep:
                        max_ep = ep
                except ValueError:
                    ep = None

            ev_type = str(obj.get("type", ""))
            pl = obj.get("payload")

            # Compaction clears all unanchored & anchored tool outputs
            if ev_type == "compacted" or (isinstance(pl, dict) and pl.get("type") == "compaction"):
                tool_summary["compaction_events_total"] += 1
                if ev_type == "compacted":
                    tool_summary["compacted_events"] += 1
                else:
                    tool_summary["response_compaction_events"] += 1
                unanchored.clear()
                anchored.clear()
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
                seen_def_4b = min(orig_bytes, default_cap_bytes)
                seen_def_3b_s = min(orig_bytes, default_cap_3b_scaled)
                if orig_bytes > default_cap_bytes:
                    tool_summary["outputs_gt_default_cap"] += 1

                h_def, _, t_def = split_head_middle_tail_utf8(text, default_cap_bytes)
                vis_def_wb = bool(ERR_WORD_BOUNDARY_RX.search(h_def) or ERR_WORD_BOUNDARY_RX.search(t_def))
                vis_def_sub = bool(ERR_SUBSTRING_RX.search(h_def) or ERR_SUBSTRING_RX.search(t_def))

                saved_entry: dict[str, tuple[int, int]] = {}
                any_saved = False
                for k, cap in cap_map_4b.items():
                    sb_4b = max(0, seen_def_4b - min(orig_bytes, cap))
                    sb_3b_s = max(0, seen_def_3b_s - min(orig_bytes, cap_map_3b_scaled[k]))
                    saved_entry[k] = (sb_4b, sb_3b_s)
                    if sb_4b > 0 or sb_3b_s > 0:
                        any_saved = True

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

                if any_saved:
                    unanchored.append(saved_entry)
            elif pt == "token_count":
                semantics_check["raw_token_count_events"] += 1
                info = pl.get("info")
                if not isinstance(info, dict):
                    semantics_check["null_info_token_count_skipped"] += 1
                    continue
                ttu = info.get("total_token_usage") or {}
                ltu = info.get("last_token_usage") or {}
                if not isinstance(ttu, dict) or not isinstance(ltu, dict):
                    semantics_check["null_info_token_count_skipped"] += 1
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

                fresh = max(0, inp - cr - cw)
                r_in, r_cr, r_cw, r_out = rates.get(cur_model, (0.0, 0.0, 0.0, 0.0))
                req_cost = (fresh * r_in + cr * r_cr + cw * r_cw + outp * r_out) / 1e6
                scanned_requests_by_epoch.append((ep, sid, req_cost))

                ms = model_acc[cur_model]
                ms["requests"] += 1
                ms["fresh_input_tokens"] += fresh
                ms["cache_read_tokens"] += cr
                ms["cache_write_tokens"] += cw
                ms["output_tokens"] += outp
                ms["reasoning_output_tokens"] += reas
                ms["total_cost_usd"] += req_cost

                use_cw_rate = cw > 0 and r_cw > 0.0
                miss_rate = r_cw if use_cw_rate else r_in
                req_save_2000_4b = 0.0
                req_save_2000_3b = 0.0

                # 1. Price PREVIOUSLY anchored outputs: cached_input_tokens > pos -> cache_read, else fresh/cache_write
                for pos, saved_map in anchored:
                    is_cached = cr > pos
                    rate = r_cr if is_cached else miss_rate
                    for k, (sb_4b, sb_3b_s) in saved_map.items():
                        lm = ms["limits"][k]
                        tok_4b = sb_4b / BYTES_PER_TOKEN
                        tok_3b_same = sb_4b / SENSITIVITY_BYTES_PER_TOKEN
                        tok_3b_sc = sb_3b_s / SENSITIVITY_BYTES_PER_TOKEN
                        if is_cached:
                            lm["saved_cache_read_tokens_4b"] += tok_4b
                        elif use_cw_rate:
                            lm["saved_cache_write_tokens_4b"] += tok_4b
                        else:
                            lm["saved_fresh_input_tokens_4b"] += tok_4b
                        usd_4b = tok_4b * rate / 1e6
                        usd_3b_same = tok_3b_same * rate / 1e6
                        usd_3b_sc = tok_3b_sc * rate / 1e6
                        lm["saved_cost_usd_4b"] += usd_4b
                        lm["saved_cost_usd_3b_same_cap"] += usd_3b_same
                        lm["saved_cost_usd_3b_scaled_cap"] += usd_3b_sc
                        if k == "2000":
                            req_save_2000_4b += usd_4b
                            req_save_2000_3b += usd_3b_same

                # 2. Anchor unanchored outputs to `pos = inp` (billing starts on the NEXT request)
                if unanchored:
                    for saved_map in unanchored:
                        anchored.append((inp, saved_map))
                    unanchored.clear()

                if ep is not None:
                    p_key = "pre_2026_12_07" if ep < dec7_ep else "post_2026_12_07"
                    period_split[p_key]["requests"] += 1
                    period_split[p_key]["cost_usd"] += req_cost
                    period_split[p_key]["save_2000_4b_usd"] += req_save_2000_4b
                    period_split[p_key]["save_2000_3b_usd"] += req_save_2000_3b

        if session_req_count > 0:
            sessions_with_requests += 1

    semantics_check["input_includes_cache_read_confirmed"] = (
        semantics_check["input_ge_cached_count"] > 0 and semantics_check["input_lt_cached_count"] == 0
    )

    total_cost = sum(m["total_cost_usd"] for m in model_acc.values())
    models_out: list[dict[str, Any]] = []
    totals_by_limit: dict[str, dict[str, Any]] = {}

    for k in cap_map_4b:
        s_in = sum(m["limits"][k]["saved_fresh_input_tokens_4b"] for m in model_acc.values())
        s_cw = sum(m["limits"][k]["saved_cache_write_tokens_4b"] for m in model_acc.values())
        s_cr = sum(m["limits"][k]["saved_cache_read_tokens_4b"] for m in model_acc.values())
        s_usd_4b = sum(m["limits"][k]["saved_cost_usd_4b"] for m in model_acc.values())
        s_usd_3b_same = sum(m["limits"][k]["saved_cost_usd_3b_same_cap"] for m in model_acc.values())
        s_usd_3b_sc = sum(m["limits"][k]["saved_cost_usd_3b_scaled_cap"] for m in model_acc.values())
        pct_4b = (s_usd_4b / total_cost * 100.0) if total_cost > 0 else 0.0
        pct_3b_same = (s_usd_3b_same / total_cost * 100.0) if total_cost > 0 else 0.0
        pct_3b_sc = (s_usd_3b_sc / total_cost * 100.0) if total_cost > 0 else 0.0
        totals_by_limit[k] = {
            "token_limit": int(k),
            "cap_bytes": cap_map_4b[k],
            "saved_fresh_input_tokens_4b": round(s_in, 2),
            "saved_cache_write_tokens_4b": round(s_cw, 2),
            "saved_cache_read_tokens_4b": round(s_cr, 2),
            "saved_cost_usd_upper_bound": round(s_usd_4b, 4),
            "pct_of_codex_total": round(pct_4b, 2),
            "sensitivity_3b_same_cap_usd": round(s_usd_3b_same, 4),
            "sensitivity_3b_same_cap_pct": round(pct_3b_same, 2),
            "sensitivity_3b_scaled_cap_bytes": cap_map_3b_scaled[k],
            "sensitivity_3b_scaled_cap_usd": round(s_usd_3b_sc, 4),
            "sensitivity_3b_scaled_cap_pct": round(pct_3b_sc, 2),
            "is_upper_bound_excluding_rereads": True,
        }

    for model_name, s in sorted(model_acc.items(), key=lambda kv: kv[1]["total_cost_usd"], reverse=True):
        r_in, r_cr, r_cw, r_out = rates.get(model_name, (0.0, 0.0, 0.0, 0.0))
        priced = any((r_in, r_cr, r_cw, r_out))
        m_cost = s["total_cost_usd"]
        m_limits: dict[str, Any] = {}
        for k in cap_map_4b:
            lm = s["limits"][k]
            s_usd = lm["saved_cost_usd_4b"]
            s_3b = lm["saved_cost_usd_3b_same_cap"]
            m_limits[k] = {
                "saved_fresh_input_tokens_4b": round(lm["saved_fresh_input_tokens_4b"], 2),
                "saved_cache_write_tokens_4b": round(lm["saved_cache_write_tokens_4b"], 2),
                "saved_cache_read_tokens_4b": round(lm["saved_cache_read_tokens_4b"], 2),
                "saved_cost_usd_upper_bound": round(s_usd, 4),
                "pct_of_model_cost": round((s_usd / m_cost * 100.0) if m_cost > 0 else 0.0, 2),
                "sensitivity_3b_same_cap_usd": round(s_3b, 4),
                "sensitivity_3b_same_cap_pct": round((s_3b / m_cost * 100.0) if m_cost > 0 else 0.0, 2),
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

    for pk, pv in period_split.items():
        c = pv["cost_usd"]
        pv["cost_usd"] = round(c, 4)
        pv["save_2000_4b_usd"] = round(pv["save_2000_4b_usd"], 4)
        pv["save_2000_3b_usd"] = round(pv["save_2000_3b_usd"], 4)
        pv["save_2000_4b_pct"] = round((pv["save_2000_4b_usd"] / c * 100.0) if c > 0 else 0.0, 2)
        pv["save_2000_3b_pct"] = round((pv["save_2000_3b_usd"] / c * 100.0) if c > 0 else 0.0, 2)

    t2000 = totals_by_limit.get("2000", {})
    pct_2000_4b = float(t2000.get("pct_of_codex_total", 0.0))
    pct_2000_3b = float(t2000.get("sensitivity_3b_same_cap_pct", 0.0))
    both_below = (pct_2000_4b < GATE_THRESHOLD_PCT) and (pct_2000_3b < GATE_THRESHOLD_PCT)
    highest_cost_model = models_out[0]["model"] if models_out and models_out[0]["total_cost_usd"] > 0 else ""

    cc_coverage = _cross_check_cc_switch(
        cc_switch_db,
        seen_session_ids=seen_session_ids,
        scanned_requests_by_epoch=scanned_requests_by_epoch,
        scan_min_ep=min_ep,
        scan_max_ep=max_ep,
    )

    return {
        "schema": "harness-foundry-exp02-offline-replay/v2.0",
        "cost_basis": {
            "kind": "public_rate_upper_bound_offline_replay",
            "is_actual_billed_invoice": False,
            "excludes_post_truncation_reread_cost": True,
            "event_order_anchor": "pos=next_dedup_token_count.input_tokens; subsequent requests: cached_input_tokens>pos -> cache_read else fresh_or_cache_write",
            "default_cap_bytes": default_cap_bytes,
            "bytes_per_token": BYTES_PER_TOKEN,
            "sensitivity_bytes_per_token": SENSITIVITY_BYTES_PER_TOKEN,
            "limit_multiplier": LIMIT_MULTIPLIER,
        },
        "scan_summary": {
            "files_discovered_total": len(files),
            "file_counts": file_counts,
            "zst_files_decompressed": zst_files_decompressed,
            "zst_decompress_failed_files": zst_decompress_failed_files,
            "zst_fail_reasons": dict(zst_fail_reasons),
            "non_zst_read_failed_files": non_zst_read_failed_files,
            "duplicate_sessions_skipped": duplicate_sessions_skipped,
            "unique_sessions_scanned": unique_sessions_scanned,
            "sessions_with_requests": sessions_with_requests,
            "date_min": date_min or "",
            "date_max": date_max or "",
            "total_codex_cost_usd": round(total_cost, 4),
            "highest_cost_model": highest_cost_model,
        },
        "cc_switch_coverage": cc_coverage,
        "period_split_2026_12_07": period_split,
        "token_semantics": semantics_check,
        "tool_outputs": tool_summary,
        "totals_by_limit": totals_by_limit,
        "models": models_out,
        "gate_decision": {
            "threshold_pct": GATE_THRESHOLD_PCT,
            "limit_2000_4b_pct": pct_2000_4b,
            "limit_2000_3b_same_cap_pct": pct_2000_3b,
            "verdict": "STOP_NOT_WORTH_TUNING" if both_below else "GATE_REACHED_STOP_AND_REPORT",
            "verdict_zh": (
                f"不值得调（4 B/tok 上限 {pct_2000_4b:.2f}% 与 3 B/tok 敏感性 {pct_2000_3b:.2f}% 均 < {GATE_THRESHOLD_PCT:.0f}% 门槛）"
                if both_below
                else f"达到 10% 门槛（4 B/tok 上限 {pct_2000_4b:.2f}%，3 B/tok 敏感性 {pct_2000_3b:.2f}%）——按复核规则先停下报告，不自动执行第二步付费实验"
            ),
            "verdict_en": (
                f"Not worth tuning (both 4 B/tok {pct_2000_4b:.2f}% and 3 B/tok {pct_2000_3b:.2f}% < {GATE_THRESHOLD_PCT:.0f}% gate)"
                if both_below
                else f"Gate reached (4 B/tok {pct_2000_4b:.2f}%, 3 B/tok {pct_2000_3b:.2f}% >= {GATE_THRESHOLD_PCT:.0f}%) — STOP and report before running paid Step 2"
            ),
        },
    }


def render_markdown(report: dict[str, Any], *, lang: str = "zh") -> str:
    zh = lang == "zh"
    sc = report["scan_summary"]
    fc = sc["file_counts"]
    sem = report["token_semantics"]
    to = report["tool_outputs"]
    gd = report["gate_decision"]
    cc = report.get("cc_switch_coverage")
    ps = report.get("period_split_2026_12_07") or {}
    lines: list[str] = []

    if zh:
        lines.append("## EXP-02 第一步：Codex `tool_output_token_limit` 离线回放汇总（修正计价 + 全量 `.jsonl`/`.jsonl.zst`）\n")
        lines.append(
            f"- **实际扫描范围**：`~/.codex/sessions`（`{fc['sessions_jsonl']}` `.jsonl` + `{fc['sessions_zst']}` `.jsonl.zst`）与 "
            f"`~/.codex/archived_sessions`（`{fc['archived_jsonl']}` `.jsonl` + `{fc['archived_zst']}` `.jsonl.zst`），"
            f"共发现 `{sc['files_discovered_total']}` 个文件（`.zst` 解压成功 `{sc['zst_files_decompressed']}`、**解压失败 `{sc['zst_decompress_failed_files']}`**），"
            f"同会话去重跳过 `{sc['duplicate_sessions_skipped']}` 个 → 实扫 **`{sc['unique_sessions_scanned']}` 个独立会话**（`{sc['sessions_with_requests']}` 个含请求，日期 `{sc['date_min']} .. {sc['date_max']}`）。"
        )
        lines.append(
            f"- **请求与事件统计**：`{sem['dedup_requests']}` 次去重请求（原始 `token_count` `{sem['raw_token_count_events']}`，重复去重 `{sem['duplicate_token_count_skipped']}`，空 `info` `{sem['null_info_token_count_skipped']}`），"
            f"`{to['total_tool_outputs']}` 条工具输出（剔除 `{to['images_excluded']}` 张图片），`{to['compacted_events']}` 次 `compacted` / `{to['response_compaction_events']}` 次 `response_item:compaction`。"
        )
        lines.append(
            f"- **`input_tokens` 语义实证**：`input >= cached` 为 `{sem['input_ge_cached_count']}/{sem['input_ge_cached_count'] + sem['input_lt_cached_count']}`，"
            f"`input + output == total` 为 `{sem['input_plus_output_eq_total_count']}/{sem['input_plus_output_eq_total_count'] + sem['input_plus_output_neq_total_count']}`，"
            f"`cache_write_input_tokens > 0` 为 `{sem['nonzero_cache_write_requests']}` 次 → 确认 `input_tokens` 包含缓存读。"
        )
        lines.append(
            f"- **计价与口径声明**：按 Codex `0.174.0` 真实顺序（输出在前、同次请求 `token_count` 在后），输出锚定 `pos = 紧随 token_count.input_tokens`，"
            f"从下一次请求起按 `cached_input_tokens > pos` 计缓存读、否则计新输入/缓存写；总费 **`${sc['total_codex_cost_usd']:.4f}`**（公开单价估算），节省额为**理论上限**（未计截断后重查成本）。"
        )
        lines.append(f"- **门槛判定（<10% 止损 / >=10% 停下报告）**：**{gd['verdict_zh']}**\n")
        lines.append("### 1. 截断阈值节省上限、3 字节敏感性与中间报错风险\n")
        lines.append("| 阈值 / 口径 | 字节上限 | 触发截断 | 较默认新增 | 节省上限 (USD) | 占实扫总费 | 仅中间含报错（词边界 / 子串） |")
        lines.append("|---|---:|---:|---:|---:|---:|---:|")
    else:
        lines.append("## EXP-02 Step 1: Offline Replay of Codex `tool_output_token_limit` (Corrected Anchor + `.jsonl`/`.jsonl.zst`)\n")
        lines.append(
            f"- **Actual Scan Scope**: `~/.codex/sessions` (`{fc['sessions_jsonl']}` `.jsonl` + `{fc['sessions_zst']}` `.jsonl.zst`) & "
            f"`~/.codex/archived_sessions` (`{fc['archived_jsonl']}` `.jsonl` + `{fc['archived_zst']}` `.jsonl.zst`): "
            f"`{sc['files_discovered_total']}` files (`.zst` decoded `{sc['zst_files_decompressed']}`, **failed `{sc['zst_decompress_failed_files']}`**), "
            f"`{sc['duplicate_sessions_skipped']}` duplicate sessions skipped -> **`{sc['unique_sessions_scanned']}` unique sessions** (`{sc['sessions_with_requests']}` with requests, `{sc['date_min']} .. {sc['date_max']}`)."
        )
        lines.append(
            f"- **Events**: `{sem['dedup_requests']}` dedup requests (raw `{sem['raw_token_count_events']}`, dup `{sem['duplicate_token_count_skipped']}`, null-info `{sem['null_info_token_count_skipped']}`), "
            f"`{to['total_tool_outputs']}` tool outputs (`{to['images_excluded']}` images stripped), `{to['compacted_events']}` `compacted` / `{to['response_compaction_events']}` `response_item:compaction`."
        )
        lines.append(
            f"- **Gate Verdict**: **{gd['verdict_en']}**\n"
        )
        lines.append("### 1. Savings Upper Bound, 3 B/token Sensitivity & Middle-Only Error Risk\n")
        lines.append("| Limit / Basis | Byte Cap | Truncated | Newly Truncated | Upper-Bound Save (USD) | % of Scanned Total | Middle-Only Error (Word / Substring) |")
        lines.append("|---|---:|---:|---:|---:|---:|---:|")

    for k, t_lim in report["totals_by_limit"].items():
        r_lim = to["by_limit"][k]
        lines.append(
            f"| `{k}` (4 B/tok) | `{t_lim['cap_bytes']:,} B` | `{r_lim['outputs_truncated']}` | `{r_lim['newly_truncated_vs_default']}` | "
            f"`${t_lim['saved_cost_usd_upper_bound']:.4f}` | **`{t_lim['pct_of_codex_total']:.2f}%`** | "
            f"`{r_lim['middle_only_error_word_boundary']}` (`{r_lim['middle_only_error_word_boundary_newly_hidden']}` new) / "
            f"`{r_lim['middle_only_error_substring']}` (`{r_lim['middle_only_error_substring_newly_hidden']}` new) |"
        )
        lines.append(
            f"| `{k}` (**3 B/tok 敏感性**, 同字节上限) | `{t_lim['cap_bytes']:,} B` | `{r_lim['outputs_truncated']}` | `{r_lim['newly_truncated_vs_default']}` | "
            f"`${t_lim['sensitivity_3b_same_cap_usd']:.4f}` | **`{t_lim['sensitivity_3b_same_cap_pct']:.2f}%`** | "
            f"同上（若上限同步按 3 B/tok 缩至 `{t_lim['sensitivity_3b_scaled_cap_bytes']:,} B`：`${t_lim['sensitivity_3b_scaled_cap_usd']:.4f}` / `{t_lim['sensitivity_3b_scaled_cap_pct']:.2f}%`） |"
            if zh
            else (
                f"| `{k}` (**3 B/tok sensitivity**, same cap) | `{t_lim['cap_bytes']:,} B` | `{r_lim['outputs_truncated']}` | `{r_lim['newly_truncated_vs_default']}` | "
                f"`${t_lim['sensitivity_3b_same_cap_usd']:.4f}` | **`{t_lim['sensitivity_3b_same_cap_pct']:.2f}%`** | "
                f"same (with scaled cap `{t_lim['sensitivity_3b_scaled_cap_bytes']:,} B`: `${t_lim['sensitivity_3b_scaled_cap_usd']:.4f}` / `{t_lim['sensitivity_3b_scaled_cap_pct']:.2f}%`) |"
            )
        )

    if cc:
        lines.append("\n### 2. CC Switch 同时间段会话覆盖率核对\n" if zh else "\n### 2. CC Switch Same-Window Coverage Check\n")
        if zh:
            lines.append(
                f"- **CC Switch `codex` 记录窗口**：`{cc['cc_switch_window_min_utc'][:10]} .. {cc['cc_switch_window_max_utc'][:10]}`，"
                f"共 `{cc['cc_switch_codex_requests']}` 次请求、`{cc['cc_switch_codex_sessions']}` 个独立会话、估算总费 `${cc['cc_switch_codex_cost_usd']:.4f}`。"
            )
            lines.append(
                f"- **会话 ID 覆盖率**：**`{cc['session_id_overlap_count']}/{cc['session_id_overlap_total']}`（`{cc['session_id_coverage_pct']:.2f}%`）**；"
                f"对应这 `{cc['session_id_overlap_count']}` 个会话在本地日志中共有 `{cc['matched_cc_sessions_local_requests']}` 次请求（`${cc['matched_cc_sessions_local_cost_usd']:.4f}`）。"
            )
            lines.append(
                f"- **同时间窗口内按时间戳对齐**：本地日志在 CC Switch 窗口内含 `{cc['local_in_cc_window_requests']}/{cc['cc_switch_codex_requests']}` 次请求（`{cc['cc_window_request_coverage_pct']:.2f}%`）、"
                f"`${cc['local_in_cc_window_cost_usd']:.4f}/${cc['cc_switch_codex_cost_usd']:.4f}`（`{cc['cc_window_cost_coverage_pct']:.2f}%`），跨 `{cc['local_in_cc_window_sessions']}` 个会话。"
            )
        else:
            lines.append(
                f"- **CC Switch `codex` Window**: `{cc['cc_switch_window_min_utc'][:10]} .. {cc['cc_switch_window_max_utc'][:10]}`, "
                f"`{cc['cc_switch_codex_requests']}` requests, `{cc['cc_switch_codex_sessions']}` sessions, `${cc['cc_switch_codex_cost_usd']:.4f}`."
            )
            lines.append(
                f"- **Session ID Coverage**: **`{cc['session_id_overlap_count']}/{cc['session_id_overlap_total']}` (`{cc['session_id_coverage_pct']:.2f}%`)**; "
                f"same-window timestamp match: `{cc['local_in_cc_window_requests']}/{cc['cc_switch_codex_requests']}` reqs (`{cc['cc_window_request_coverage_pct']:.2f}%`), "
                f"`${cc['local_in_cc_window_cost_usd']:.4f}/${cc['cc_switch_codex_cost_usd']:.4f}` (`{cc['cc_window_cost_coverage_pct']:.2f}%`)."
            )

    if ps.get("pre_2026_12_07", {}).get("requests") or ps.get("post_2026_12_07", {}).get("requests"):
        pre, post = ps["pre_2026_12_07"], ps["post_2026_12_07"]
        lines.append("\n### 3. `2026-12-07` 之前 / 之后时段拆解（注：同期主力模型亦发生切换，差距不可单归因于 `.ripgreprc`/`rg`/`fd`）\n" if zh else "\n### 3. Before vs After `2026-12-07` Split (Note: primary model mix also shifted; gap cannot be attributed to `.ripgreprc`/`rg`/`fd`)\n")
        if zh:
            lines.append(f"- **`2026-12-07` 之前**：`{pre['requests']}` 次请求，总费 `${pre['cost_usd']:.4f}`，`2000` 上限 `${pre['save_2000_4b_usd']:.4f}`（**`{pre['save_2000_4b_pct']:.2f}%`**，3 B/tok `{pre['save_2000_3b_pct']:.2f}%`）。")
            lines.append(f"- **`2026-12-07` 之后**：`{post['requests']}` 次请求，总费 `${post['cost_usd']:.4f}`，`2000` 上限 `${post['save_2000_4b_usd']:.4f}`（**`{post['save_2000_4b_pct']:.2f}%`**，3 B/tok `{post['save_2000_3b_pct']:.2f}%`）。")
        else:
            lines.append(f"- **Before `2026-12-07`**: `{pre['requests']}` reqs, `${pre['cost_usd']:.4f}`, `2000` cap `${pre['save_2000_4b_usd']:.4f}` (**`{pre['save_2000_4b_pct']:.2f}%`**, 3 B/tok `{pre['save_2000_3b_pct']:.2f}%`).")
            lines.append(f"- **On/After `2026-12-07`**: `{post['requests']}` reqs, `${post['cost_usd']:.4f}`, `2000` cap `${post['save_2000_4b_usd']:.4f}` (**`{post['save_2000_4b_pct']:.2f}%`**, 3 B/tok `{post['save_2000_3b_pct']:.2f}%`).")

    lines.append("\n### 4. 按模型拆分（公开单价折算）\n" if zh else "\n### 4. Per-Model Breakdown (Public-Rate Estimates)\n")
    if zh:
        lines.append("| 模型 | 请求数 | 官方单价 ($/1M: in/cr/cw/out) | 总费用 (USD) | `2000` (4 B/tok) | `2000` (3 B/tok) | `4000` (4 B/tok) |")
    else:
        lines.append("| Model | Requests | Official Rate ($/1M: in/cr/cw/out) | Total Cost (USD) | `2000` (4 B/tok) | `2000` (3 B/tok) | `4000` (4 B/tok) |")
    lines.append("|---|---:|---|---:|---:|---:|---:|")
    for m in report["models"]:
        r = m["rates_per_million_usd"]
        rate_str = f"`{r['input']}/{r['cache_read']}/{r['cache_write']}/{r['output']}`" if m["priced"] else ("`未定价 ($0)`" if zh else "`unpriced ($0)`")
        l2 = m["limits"].get("2000")
        l4 = m["limits"].get("4000")
        s2_4 = f"`${l2['saved_cost_usd_upper_bound']:.4f}` (`{l2['pct_of_model_cost']:.2f}%`)" if l2 else "—"
        s2_3 = f"`${l2['sensitivity_3b_same_cap_usd']:.4f}` (`{l2['sensitivity_3b_same_cap_pct']:.2f}%`)" if l2 else "—"
        s4_4 = f"`${l4['saved_cost_usd_upper_bound']:.4f}` (`{l4['pct_of_model_cost']:.2f}%`)" if l4 else "—"
        lines.append(f"| `{m['model']}` | `{m['requests']}` | {rate_str} | `${m['total_cost_usd']:.4f}` | {s2_4} | {s2_3} | {s4_4} |")

    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(
        prog="replay_codex_tool_limit.py",
        description="EXP-02 Step 1 read-only offline replay of Codex tool_output_token_limit (zero model calls, zero PII).",
    )
    ap.add_argument("--sessions-dir", type=Path, default=DEFAULT_SESSIONS_DIR)
    ap.add_argument(
        "--archived-sessions-dir",
        type=Path,
        default=None,
        help="Optional archived_sessions directory (auto-defaults to ~/.codex/archived_sessions when using default --sessions-dir)",
    )
    ap.add_argument("--limits", default="2000,4000", help="Comma-separated token limits to simulate (default: 2000,4000)")
    ap.add_argument("--default-cap-bytes", type=int, default=DEFAULT_CAP_BYTES)
    ap.add_argument(
        "--cc-switch-db",
        type=Path,
        default=DEFAULT_CC_SWITCH_DB,
        help="Optional read-only CC Switch SQLite DB for pricing & same-window coverage check (pass 'none' to disable)",
    )
    ap.add_argument("--lang", choices=["zh", "en"], default="zh")
    ap.add_argument("--json", action="store_true", dest="as_json")
    args = ap.parse_args()

    archived_dir = args.archived_sessions_dir
    if archived_dir is None and args.sessions_dir.resolve() == DEFAULT_SESSIONS_DIR.resolve():
        archived_dir = DEFAULT_ARCHIVED_SESSIONS_DIR

    cc_db: Path | None = None
    if args.cc_switch_db is not None and str(args.cc_switch_db).lower() != "none":
        cc_db = args.cc_switch_db

    limits = tuple(int(x.strip()) for x in args.limits.split(",") if x.strip())
    rates = _load_optional_pricing_db(cc_db)
    report = replay_codex_sessions(
        args.sessions_dir,
        archived_sessions_dir=archived_dir,
        limits=limits,
        default_cap_bytes=args.default_cap_bytes,
        pricing=rates,
        cc_switch_db=cc_db,
    )
    if args.as_json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(render_markdown(report, lang=args.lang))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
