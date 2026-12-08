#!/usr/bin/env python3
"""Generate pure-Chinese (assets/charts/zh/*.svg) and pure-English (assets/charts/en/*.svg)
Before-vs-After comparison SVGs directly from structured JSON under data/comparisons/.
"""

from __future__ import annotations

import json
import sys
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


def generate_step_svgs(step_data: dict[str, Any], lang: str) -> list[dict[str, Any]]:
    out_dir = REPO_ROOT / "assets" / "charts" / lang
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
        write_svg(out_dir / f"{st['id']}.svg", svg)
        summary_rows.append(
            {
                "step": st[f"title{suf}"].split("：", 1)[-1].split(": ", 1)[-1].split(" — ")[0],
                "before": st[f"summary_before{suf}"],
                "after": st[f"summary_after{suf}"],
                "delta": st[f"summary_delta{suf}"],
                "tone": "good",
            }
        )
    return summary_rows


def generate_ab_svgs(ab_data: dict[str, Any], lang: str) -> list[dict[str, Any]]:
    out_dir = REPO_ROOT / "assets" / "charts" / lang
    suf = f"_{lang}"
    summary_rows: list[dict[str, Any]] = []

    for exp in ab_data["experiments"]:
        b = exp["before"]
        a = exp["after"]

        # Billable equivalent tokens (OpenAI prompt cache read = 0.1x fresh input; output shown separately)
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

        d_wall, t_wall = _fmt_speedup_or_pct(b_wall, a_wall, lang)
        d_fresh, t_fresh = _fmt_pct_delta(b_fresh, a_fresh, lang)
        d_out, t_out = _fmt_pct_delta(b_out, a_out, lang)
        d_bytes, t_bytes = _fmt_pct_delta(b_bytes, a_bytes, lang)

        if lang == "zh":
            gate_str = f"外部单测门禁：优化前 {'通过' if b['ground_truth_pytest_pass'] else '失败'} / 优化后 {'通过' if a['ground_truth_pytest_pass'] else '失败'}"
            footer = f"锁定模型：{ab_data['model']}（思考强度 {ab_data['reasoning_effort']}） · {gate_str} · 命令轮次：{b_calls} → {a_calls}"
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
                    "label": "Shell 返回上下文体积",
                    "sub_label": "进入上下文的终端标准输出总字节数",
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
            gate_str = f"External pytest gate: Before {'PASS' if b['ground_truth_pytest_pass'] else 'FAIL'} / After {'PASS' if a['ground_truth_pytest_pass'] else 'FAIL'}"
            footer = f"Locked model: {ab_data['model']} (reasoning={ab_data['reasoning_effort']}) · {gate_str} · Shell calls: {b_calls} → {a_calls}"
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
                    "label": "Shell Stdout Context Volume",
                    "sub_label": "Raw bytes injected from shell into LLM context",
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
        write_svg(out_dir / f"{exp['chart_id']}.svg", svg)
        summary_rows.append(
            {
                "step": sum_step,
                "before": sum_b,
                "after": sum_a,
                "delta": sum_d,
                "tone": "good" if (a_wall <= b_wall or a_fresh <= b_fresh) else "neutral",
            }
        )
    return summary_rows


def main() -> None:
    step_data = json.loads((REPO_ROOT / "data" / "comparisons" / "step-before-after.json").read_text(encoding="utf-8"))
    ab_path = REPO_ROOT / "data" / "comparisons" / "codex-ab-token-runs.json"
    ab_data = json.loads(ab_path.read_text(encoding="utf-8")) if ab_path.exists() else None

    for lang in ("zh", "en"):
        summary_rows = generate_step_svgs(step_data, lang)
        if ab_data:
            summary_rows.extend(generate_ab_svgs(ab_data, lang))

        if lang == "zh":
            title = "全流程优化前后效果全景总结"
            subtitle = "严格控制变量优化前与优化后实测对照 · 零降模型 · 零降思考 · 零关沙箱"
            footer = "数据来源：data/comparisons/*.json（全部同机真实执行，可通过 bench/ 脚本一键复现）"
        else:
            title = "End-to-End Optimization Before vs After Summary"
            subtitle = "Controlled Before-vs-After measurements on the same workstation · Zero model/reasoning/sandbox downgrade"
            footer = "Source: data/comparisons/*.json (reproducible via scripts in bench/ and scripts/)"

        sum_svg = render_summary_svg(
            title=title,
            subtitle=subtitle,
            items=summary_rows,
            footer_note=footer,
            lang=lang,
        )
        write_svg(REPO_ROOT / "assets" / "charts" / lang / "summary.svg", sum_svg)

    print("REPO_CHARTS_GENERATED langs=zh,en")


if __name__ == "__main__":
    main()
