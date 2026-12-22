#!/usr/bin/env python3
"""Generate pure-Chinese (assets/charts/zh/*.svg) and pure-English (assets/charts/en/*.svg)
Before-vs-After comparison SVGs directly from structured JSON under data/comparisons/.

Exposes `render_all_repo_svgs(repo_root)` for zero-write in-memory parity checks in CI.
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import json
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))
from render_visuals import render_step_comparison_svg, render_summary_svg, write_svg  # noqa: E402


def _fmt_pct_delta(before: float, after: float, lang: str) -> tuple[str, str]:
    if before <= 0:
        return ("持平" if lang == "zh" else "Flat"), "neutral"
    pct = ((after - before) / before) * 100.0
    if abs(pct) < 1.0:
        return ("基本持平" if lang == "zh" else "Flat"), "neutral"
    if pct < 0:
        return (f"降低 {abs(pct):.1f}%" if lang == "zh" else f"-{abs(pct):.1f}%"), "good"
    return (f"增加 {pct:.1f}%" if lang == "zh" else f"+{pct:.1f}%"), "neutral"


def _fmt_speedup_or_pct(before: float, after: float, lang: str) -> tuple[str, str]:
    if after > 0 and before / after >= 1.5:
        ratio = before / after
        return (f"提速 {ratio:.1f}×" if lang == "zh" else f"{ratio:.1f}× faster"), "good"
    return _fmt_pct_delta(before, after, lang)


def _arm_gate_pass(arm: dict[str, Any]) -> tuple[bool, str]:
    if "ground_truth_unittest_pass" in arm:
        return bool(arm["ground_truth_unittest_pass"]), "unittest"
    return bool(arm.get("ground_truth_pytest_pass", False)), "pytest_archived"


def build_step_svgs(step_data: dict[str, Any], lang: str) -> tuple[dict[str, str], list[dict[str, Any]]]:
    svgs: dict[str, str] = {}
    summary_rows: list[dict[str, Any]] = []
    suf = f"_{lang}"

    for st in step_data["steps"]:
        rows = []
        for r in st["rows"]:
            rows.append(
                {
                    "label": r[f"label{suf}"],
                    "sub_label": r.get(f"sub{suf}", ""),
                    "before_val": r["before_val"],
                    "after_val": r["after_val"],
                    "before_text": r[f"before_text{suf}"],
                    "after_text": r[f"after_text{suf}"],
                    "delta_text": r[f"delta{suf}"],
                    "tone": r.get("tone", "good"),
                }
            )
        svg = render_step_comparison_svg(
            title=st[f"title{suf}"],
            subtitle=st[f"subtitle{suf}"],
            badge=st[f"badge{suf}"],
            rows=rows,
            footer_note=st[f"footer{suf}"],
            lang=lang,
        )
        svgs[f"{lang}/{st['id']}.svg"] = svg
        summary_rows.append(
            {
                "step": st[f"title{suf}"].split("：", 1)[-1].split(": ", 1)[-1].split(" — ")[0],
                "before": st[f"summary_before{suf}"],
                "after": st[f"summary_after{suf}"],
                "delta": st[f"summary_delta{suf}"],
                "tone": "good",
            }
        )
    return svgs, summary_rows


def build_ab_svgs(ab_data: dict[str, Any], lang: str) -> tuple[dict[str, str], list[dict[str, Any]]]:
    svgs: dict[str, str] = {}
    suf = f"_{lang}"
    summary_rows: list[dict[str, Any]] = []

    for exp in ab_data["experiments"]:
        b = exp["before"]
        a = exp["after"]

        b_fresh = int(b["fresh_input_tokens"])
        a_fresh = int(a["fresh_input_tokens"])
        b_total_in = int(b["input_tokens_total"])
        a_total_in = int(a["input_tokens_total"])
        b_out = int(b["output_tokens"])
        a_out = int(a["output_tokens"])
        b_wall = float(b["wall_clock_s"])
        a_wall = float(a["wall_clock_s"])
        b_bytes = int(b["shell_stdout_bytes"])
        a_bytes = int(a["shell_stdout_bytes"])
        b_calls = int(b["tool_calls"])
        a_calls = int(a["tool_calls"])
        b_pass, gate_kind = _arm_gate_pass(b)
        a_pass, _ = _arm_gate_pass(a)

        d_wall, t_wall = _fmt_speedup_or_pct(b_wall, a_wall, lang)
        d_fresh, t_fresh = _fmt_pct_delta(b_fresh, a_fresh, lang)
        d_out, t_out = _fmt_pct_delta(b_out, a_out, lang)
        d_bytes, t_bytes = _fmt_pct_delta(b_bytes, a_bytes, lang)

        if lang == "zh":
            gate_lbl = "外部独立单测门禁" if gate_kind == "unittest" else "外部测试门禁（历史归档）"
            gate_str = f"{gate_lbl}：优化前 {'通过' if b_pass else '失败'} / 优化后 {'通过' if a_pass else '失败'}"
            footer = f"锁定模型：{ab_data['model']}（{ab_data['reasoning_effort']}，n=1 对多变量，测试用目录排除） · {gate_str} · 调用：{b_calls} → {a_calls}"
            rows = [
                {
                    "label": "端到端任务耗时",
                    "sub_label": f"含检索、改码与单测（命令调用 {b_calls} → {a_calls} 次）",
                    "before_val": b_wall,
                    "after_val": a_wall,
                    "before_text": f"{b_wall:.1f} 秒",
                    "after_text": f"{a_wall:.1f} 秒",
                    "delta_text": d_wall,
                    "tone": t_wall,
                },
                {
                    "label": "新增输入 Token（非缓存）",
                    "sub_label": "按含缓存口径精确扣减 cached_input 后",
                    "before_val": b_fresh,
                    "after_val": a_fresh,
                    "before_text": f"{b_fresh:,}",
                    "after_text": f"{a_fresh:,}",
                    "delta_text": d_fresh,
                    "tone": t_fresh,
                },
                {
                    "label": "模型输出 Token（含推理）",
                    "sub_label": f"总输入（含缓存）：{b_total_in:,} → {a_total_in:,}",
                    "before_val": b_out,
                    "after_val": a_out,
                    "before_text": f"{b_out:,}",
                    "after_text": f"{a_out:,}",
                    "delta_text": d_out,
                    "tone": t_out,
                },
                {
                    "label": "截断前 Shell 原始输出",
                    "sub_label": "截断前字节（Codex 单条送模上限 10,000 token）",
                    "before_val": max(b_bytes, 1),
                    "after_val": max(a_bytes, 1),
                    "before_text": f"{b_bytes / 1024:.1f} KB" if b_bytes >= 1024 else f"{b_bytes} B",
                    "after_text": f"{a_bytes / 1024:.1f} KB" if a_bytes >= 1024 else f"{a_bytes} B",
                    "delta_text": d_bytes,
                    "tone": t_bytes,
                },
            ]
            sum_step = exp["short_label_zh"]
            sum_b = f"{b_wall:.1f} 秒 / {b_fresh / 1000:.1f}k 新增"
            sum_a = f"{a_wall:.1f} 秒 / {a_fresh / 1000:.1f}k 新增"
            wall_pct = abs((a_wall - b_wall) / b_wall * 100.0) if b_wall else 0.0
            fresh_pct = abs((a_fresh - b_fresh) / b_fresh * 100.0) if b_fresh else 0.0
            sum_d = f"耗时 -{wall_pct:.0f}% · Token -{fresh_pct:.0f}%"
        else:
            gate_lbl = "Isolated unittest gate" if gate_kind == "unittest" else "External test gate (archived pytest_pass)"
            gate_str = f"{gate_lbl}: Before {'PASS' if b_pass else 'FAIL'} / After {'PASS' if a_pass else 'FAIL'}"
            footer = f"Locked: {ab_data['model']} ({ab_data['reasoning_effort']}, n=1 multi-var, bench globs) · {gate_str} · Calls: {b_calls} → {a_calls}"
            rows = [
                {
                    "label": "End-to-End Wall Time",
                    "sub_label": f"Search + fix + verify ({b_calls} → {a_calls} shell calls)",
                    "before_val": b_wall,
                    "after_val": a_wall,
                    "before_text": f"{b_wall:.1f} s",
                    "after_text": f"{a_wall:.1f} s",
                    "delta_text": d_wall,
                    "tone": t_wall,
                },
                {
                    "label": "Fresh Input Tokens",
                    "sub_label": "Adjusted (input_tokens - cached_input_tokens)",
                    "before_val": b_fresh,
                    "after_val": a_fresh,
                    "before_text": f"{b_fresh:,}",
                    "after_text": f"{a_fresh:,}",
                    "delta_text": d_fresh,
                    "tone": t_fresh,
                },
                {
                    "label": "Output + Reasoning Tokens",
                    "sub_label": f"Total input incl. cache: {b_total_in:,} → {a_total_in:,}",
                    "before_val": b_out,
                    "after_val": a_out,
                    "before_text": f"{b_out:,}",
                    "after_text": f"{a_out:,}",
                    "delta_text": d_out,
                    "tone": t_out,
                },
                {
                    "label": "Pre-Truncation Shell Stdout",
                    "sub_label": "Raw aggregated_output before Codex 10k-tok cap",
                    "before_val": max(b_bytes, 1),
                    "after_val": max(a_bytes, 1),
                    "before_text": f"{b_bytes / 1024:.1f} KB" if b_bytes >= 1024 else f"{b_bytes} B",
                    "after_text": f"{a_bytes / 1024:.1f} KB" if a_bytes >= 1024 else f"{a_bytes} B",
                    "delta_text": d_bytes,
                    "tone": t_bytes,
                },
            ]
            sum_step = exp["short_label_en"]
            sum_b = f"{b_wall:.1f}s / {b_fresh / 1000:.1f}k fresh"
            sum_a = f"{a_wall:.1f}s / {a_fresh / 1000:.1f}k fresh"
            wall_pct = abs((a_wall - b_wall) / b_wall * 100.0) if b_wall else 0.0
            fresh_pct = abs((a_fresh - b_fresh) / b_fresh * 100.0) if b_fresh else 0.0
            sum_d = f"-{wall_pct:.0f}% time · -{fresh_pct:.0f}% tok"

        badge = exp[f"badge{suf}"]
        svg = render_step_comparison_svg(
            title=exp[f"title{suf}"],
            subtitle=exp[f"subtitle{suf}"],
            badge=badge,
            rows=rows,
            footer_note=footer,
            lang=lang,
        )
        svgs[f"{lang}/{exp['chart_id']}.svg"] = svg
        summary_rows.append(
            {
                "step": sum_step,
                "before": sum_b,
                "after": sum_a,
                "delta": sum_d,
                "tone": "good" if (a_wall <= b_wall or a_fresh <= b_fresh) else "neutral",
            }
        )
    return svgs, summary_rows


def render_all_repo_svgs(repo_root: Path = REPO_ROOT) -> dict[str, str]:
    """Deterministically render all bilingual repo SVGs in memory without writing to disk."""
    step_data = json.loads((repo_root / "data" / "comparisons" / "step-before-after.json").read_text(encoding="utf-8"))
    ab_path = repo_root / "data" / "comparisons" / "codex-ab-token-runs.json"
    ab_data = json.loads(ab_path.read_text(encoding="utf-8")) if ab_path.exists() else None

    all_svgs: dict[str, str] = {}
    for lang in ("zh", "en"):
        step_svgs, summary_rows = build_step_svgs(step_data, lang)
        all_svgs.update(step_svgs)
        if ab_data:
            ab_svgs, ab_rows = build_ab_svgs(ab_data, lang)
            all_svgs.update(ab_svgs)
            summary_rows.extend(ab_rows)

        if lang == "zh":
            title = "全流程优化前后效果全景总结"
            subtitle = "同机控制变量优化前与优化后实测对照 · 零降模型 · 零降思考 · 零关沙箱"
            footer = "数据来源：data/comparisons/*.json（按各步注明单机样本量与对应复测脚本范围）"
        else:
            title = "End-to-End Optimization Before vs After Summary"
            subtitle = "Same-host controlled Before-vs-After measurements · Zero model/reasoning/sandbox downgrade"
            footer = "Source: data/comparisons/*.json (per-step sample scope and optional reproducers in bench/ and scripts/)"

        sum_svg = render_summary_svg(
            title=title,
            subtitle=subtitle,
            items=summary_rows,
            footer_note=footer,
            lang=lang,
        )
        all_svgs[f"{lang}/summary.svg"] = sum_svg
    return all_svgs


def main() -> None:
    rendered = render_all_repo_svgs(REPO_ROOT)
    for rel_key, svg_txt in rendered.items():
        write_svg(REPO_ROOT / "assets" / "charts" / rel_key, svg_txt)
    print(f"REPO_CHARTS_GENERATED count={len(rendered)} langs=zh,en")


if __name__ == "__main__":
    main()
