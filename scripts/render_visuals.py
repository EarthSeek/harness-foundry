#!/usr/bin/env python3
"""Pure-stdlib bilingual (zh / en) visual renderer for Before-vs-After optimization proof.

Generates:
1. Crisp GitHub-native vector SVGs (readable on both Light and Dark GitHub themes)
   - Step-embedded Before-vs-After comparison SVG cards
   - Controlled A/B real Token + Latency + Quality comparison SVG cards
   - Executive Summary Before-vs-After scorecard SVG
2. Clean inline Markdown + Unicode proportional bars for immediate terminal / chat output
3. Minimal zero-JS, zero-CDN offline single-file HTML summary report (inline SVGs only)
"""

from __future__ import annotations

import html
import sys
from pathlib import Path
from typing import Any

sys.dont_write_bytecode = True

FONT_ZH = "'Microsoft YaHei', 'PingFang SC', 'Noto Sans CJK SC', 'Segoe UI', system-ui, sans-serif"
FONT_EN = "'Segoe UI', -apple-system, BlinkMacSystemFont, 'Inter', system-ui, sans-serif"
FONT_MONO = "'Cascadia Code', 'JetBrains Mono', Consolas, monospace"

# Palette designed for crisp contrast on BOTH GitHub light & dark themes
C_BG = "#0f172a"
C_CARD = "#162033"
C_BORDER = "#334155"
C_TEXT = "#f8fafc"
C_MUTED = "#94a3b8"
C_BEFORE = "#f43f5e"      # Coral red for Before
C_BEFORE_BG = "#3b1725"
C_AFTER = "#10b981"       # Emerald for After
C_AFTER_BG = "#0c2e25"
C_ACCENT = "#38bdf8"      # Sky blue for badges / highlights
C_AMBER = "#f59e0b"
C_TRACK = "#1e293b"

LABELS = {
    "zh": {
        "before": "优化前",
        "after": "优化后",
        "metric": "对比维度",
        "delta": "优化效果",
        "lower_better": "越低越好",
        "higher_better": "越高越好",
        "pass": "通过",
        "fail": "失败",
        "quality_gate": "外部单测门禁",
        "model_locked": "锁定模型与思考强度",
        "summary_title": "全流程优化前后效果总览",
        "summary_sub": "每项指标均为严格控制变量前后实测对比 · 零降模型 · 零降思考 · 零关沙箱",
        "report_title": "本机 AI Agent 执行环境优化对比报告",
        "report_generated": "生成时间",
        "report_steps_done": "已完成对比步骤",
        "step_label": "步骤",
        "status_improved": "已改善",
        "status_ready": "已达标",
        "status_pending": "待优化",
        "status_unchanged": "无变化",
        "no_data": "未测量",
    },
    "en": {
        "before": "Before",
        "after": "After",
        "metric": "Metric",
        "delta": "Impact",
        "lower_better": "Lower is better",
        "higher_better": "Higher is better",
        "pass": "PASS",
        "fail": "FAIL",
        "quality_gate": "External Pytest Gate",
        "model_locked": "Locked Model & Reasoning",
        "summary_title": "End-to-End Optimization Before vs After Summary",
        "summary_sub": "Controlled Before-vs-After measurements · Zero model downgrade · Zero sandbox weakening",
        "report_title": "Local AI Agent Execution Optimization Comparison Report",
        "report_generated": "Generated",
        "report_steps_done": "Verified Steps",
        "step_label": "Step",
        "status_improved": "Improved",
        "status_ready": "Compliant",
        "status_pending": "Action Needed",
        "status_unchanged": "Unchanged",
        "no_data": "N/A",
    },
}


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _font(lang: str) -> str:
    return FONT_ZH if lang == "zh" else FONT_EN


def _fmt_num(val: float | int, unit: str = "") -> str:
    if isinstance(val, int) or float(val).is_integer():
        s = f"{int(round(float(val))):,}"
    elif abs(val) >= 100:
        s = f"{val:,.1f}"
    elif abs(val) >= 10:
        s = f"{val:,.2f}".rstrip("0").rstrip(".")
    else:
        s = f"{val:,.2f}".rstrip("0").rstrip(".")
    return f"{s} {unit}".strip() if unit else s


def render_step_comparison_svg(
    title: str,
    subtitle: str,
    badge: str,
    rows: list[dict[str, Any]],
    footer_note: str,
    lang: str = "zh",
) -> str:
    """Render a crisp paired Before-vs-After horizontal bar SVG card for one optimization step.

    Each row dict:
      - label: str (localized metric label)
      - before_val: float
      - after_val: float
      - before_text: str (optional formatted display text)
      - after_text: str (optional formatted display text)
      - unit: str
      - delta_text: str (e.g. "提速 106×" or "106× faster")
      - higher_is_better: bool (default False)
    """
    L = LABELS[lang]
    font = _font(lang)
    width = 920
    header_h = 84
    row_h = 74
    footer_h = 44
    height = header_h + len(rows) * row_h + footer_h + 14

    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="{_esc(title)}">',
        "  <defs>",
        f'    <style>.t{{font-family:{font};}} .m{{font-family:{FONT_MONO};}}</style>',
        "  </defs>",
        f'  <rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="14" fill="{C_BG}" stroke="{C_BORDER}" stroke-width="1.5"/>',
        # Header
        f'  <text x="26" y="34" class="t" font-size="15.5" font-weight="700" fill="{C_TEXT}">{_esc(title)}</text>',
        f'  <text x="26" y="56" class="t" font-size="11.5" fill="{C_MUTED}">{_esc(subtitle)}</text>',
        # Legend & badge top-right
        f'  <rect x="{width - 228}" y="15" width="204" height="24" rx="12" fill="{C_AFTER_BG}" stroke="{C_AFTER}" stroke-width="1"/>',
        f'  <text x="{width - 126}" y="31" text-anchor="middle" class="t" font-size="11.5" font-weight="700" fill="{C_AFTER}">{_esc(badge)}</text>',
        # Legend dots
        f'  <rect x="{width - 210}" y="49" width="10" height="10" rx="2" fill="{C_BEFORE}"/>',
        f'  <text x="{width - 194}" y="58" class="t" font-size="11" fill="{C_MUTED}">{_esc(L["before"])}</text>',
        f'  <rect x="{width - 118}" y="49" width="10" height="10" rx="2" fill="{C_AFTER}"/>',
        f'  <text x="{width - 102}" y="58" class="t" font-size="11" fill="{C_MUTED}">{_esc(L["after"])}</text>',
        f'  <line x1="24" y1="{header_h - 6}" x2="{width - 24}" y2="{header_h - 6}" stroke="{C_BORDER}" stroke-width="1"/>',
    ]

    bar_x = 276
    bar_max_w = 340
    val_x = bar_x + bar_max_w + 14
    badge_x = width - 138

    for idx, r in enumerate(rows):
        y = header_h + idx * row_h
        b_val = float(r.get("before_val", 0))
        a_val = float(r.get("after_val", 0))
        unit = r.get("unit", "")
        b_txt = r.get("before_text") or _fmt_num(b_val, unit)
        a_txt = r.get("after_text") or _fmt_num(a_val, unit)
        delta_txt = r.get("delta_text", "")
        max_v = max(b_val, a_val, 1e-9)

        # Keep very small positive bars still visible (min 6 px) while 0 is 3 px stub
        b_w = max(3, int(round((b_val / max_v) * bar_max_w))) if b_val > 0 else 3
        a_w = max(6, int(round((a_val / max_v) * bar_max_w))) if a_val > 0 else 3
        if b_val > 0 and b_w < 6:
            b_w = 6

        parts.append(
            f'  <rect x="24" y="{y + 4}" width="{width - 48}" height="{row_h - 10}" rx="9" fill="{C_CARD}" stroke="{C_BORDER}" stroke-opacity="0.55" stroke-width="1"/>'
        )
        # Metric title (2 lines if long)
        label = str(r["label"])
        sub_label = str(r.get("sub_label", ""))
        if sub_label:
            parts.append(f'  <text x="38" y="{y + 30}" class="t" font-size="13" font-weight="600" fill="{C_TEXT}">{_esc(label)}</text>')
            parts.append(f'  <text x="38" y="{y + 49}" class="t" font-size="11" fill="{C_MUTED}">{_esc(sub_label)}</text>')
        else:
            parts.append(f'  <text x="38" y="{y + 41}" class="t" font-size="13" font-weight="600" fill="{C_TEXT}">{_esc(label)}</text>')

        # Before bar
        parts.append(f'  <rect x="{bar_x}" y="{y + 15}" width="{bar_max_w}" height="16" rx="4" fill="{C_TRACK}"/>')
        parts.append(f'  <rect x="{bar_x}" y="{y + 15}" width="{b_w}" height="16" rx="4" fill="{C_BEFORE}"/>')
        parts.append(f'  <text x="{val_x}" y="{y + 27}" class="m" font-size="11.5" fill="{C_MUTED}">{_esc(b_txt)}</text>')

        # After bar
        parts.append(f'  <rect x="{bar_x}" y="{y + 38}" width="{bar_max_w}" height="16" rx="4" fill="{C_TRACK}"/>')
        parts.append(f'  <rect x="{bar_x}" y="{y + 38}" width="{a_w}" height="16" rx="4" fill="{C_AFTER}"/>')
        parts.append(f'  <text x="{val_x}" y="{y + 50}" class="m" font-size="11.5" font-weight="700" fill="{C_TEXT}">{_esc(a_txt)}</text>')

        # Delta pill
        is_warn = str(r.get("tone", "good")) == "neutral"
        pill_bg = "#1e293b" if is_warn else C_AFTER_BG
        pill_fg = C_ACCENT if is_warn else C_AFTER
        parts.append(f'  <rect x="{badge_x}" y="{y + 22}" width="112" height="28" rx="8" fill="{pill_bg}" stroke="{pill_fg}" stroke-opacity="0.7" stroke-width="1"/>')
        parts.append(f'  <text x="{badge_x + 56}" y="{y + 40}" text-anchor="middle" class="t" font-size="12" font-weight="700" fill="{pill_fg}">{_esc(delta_txt)}</text>')

    # Footer
    fy = height - 18
    parts.append(f'  <text x="26" y="{fy}" class="t" font-size="11" fill="{C_MUTED}">{_esc(footer_note)}</text>')
    parts.append("</svg>\n")
    return "\n".join(parts)


def render_summary_svg(
    title: str,
    subtitle: str,
    items: list[dict[str, Any]],
    footer_note: str,
    lang: str = "zh",
) -> str:
    """Render a compact Executive Summary Scorecard SVG across all steps."""
    L = LABELS[lang]
    font = _font(lang)
    width = 960
    header_h = 84
    col_h = 30
    row_h = 46
    footer_h = 42
    height = header_h + col_h + len(items) * row_h + footer_h + 12

    col_step = 28
    col_before = 306
    col_after = 540
    col_delta = 762
    pill_w = 172

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="{_esc(title)}">',
        "  <defs>",
        f'    <style>.t{{font-family:{font};}} .m{{font-family:{FONT_MONO};}}</style>',
        "  </defs>",
        f'  <rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="14" fill="{C_BG}" stroke="{C_BORDER}" stroke-width="1.5"/>',
        f'  <text x="28" y="34" class="t" font-size="17" font-weight="700" fill="{C_TEXT}">{_esc(title)}</text>',
        f'  <text x="28" y="57" class="t" font-size="12" fill="{C_MUTED}">{_esc(subtitle)}</text>',
        f'  <line x1="24" y1="{header_h - 6}" x2="{width - 24}" y2="{header_h - 6}" stroke="{C_BORDER}" stroke-width="1"/>',
        # Column headers
        f'  <text x="{col_step}" y="{header_h + 16}" class="t" font-size="11.5" font-weight="700" fill="{C_MUTED}">{_esc(L["metric"])}</text>',
        f'  <text x="{col_before}" y="{header_h + 16}" class="t" font-size="11.5" font-weight="700" fill="{C_BEFORE}">{_esc(L["before"])}</text>',
        f'  <text x="{col_after}" y="{header_h + 16}" class="t" font-size="11.5" font-weight="700" fill="{C_AFTER}">{_esc(L["after"])}</text>',
        f'  <text x="{col_delta + pill_w // 2}" y="{header_h + 16}" text-anchor="middle" class="t" font-size="11.5" font-weight="700" fill="{C_ACCENT}">{_esc(L["delta"])}</text>',
    ]

    for idx, it in enumerate(items):
        y = header_h + col_h + idx * row_h
        fill = C_CARD if idx % 2 == 0 else "#121c2e"
        parts.append(
            f'  <rect x="24" y="{y + 2}" width="{width - 48}" height="{row_h - 6}" rx="7" fill="{fill}" stroke="{C_BORDER}" stroke-opacity="0.4" stroke-width="1"/>'
        )
        parts.append(f'  <text x="{col_step + 8}" y="{y + 27}" class="t" font-size="12.5" font-weight="600" fill="{C_TEXT}">{_esc(it["step"])}</text>')
        parts.append(f'  <text x="{col_before}" y="{y + 27}" class="m" font-size="11.5" fill="#fda4af">{_esc(it["before"])}</text>')
        parts.append(f'  <text x="{col_after}" y="{y + 27}" class="m" font-size="11.5" font-weight="700" fill="#6ee7b7">{_esc(it["after"])}</text>')

        tone = it.get("tone", "good")
        bg = C_AFTER_BG if tone == "good" else "#1e293b"
        fg = C_AFTER if tone == "good" else C_ACCENT
        parts.append(f'  <rect x="{col_delta}" y="{y + 10}" width="{pill_w}" height="24" rx="12" fill="{bg}" stroke="{fg}" stroke-opacity="0.7" stroke-width="1"/>')
        parts.append(f'  <text x="{col_delta + pill_w // 2}" y="{y + 26}" text-anchor="middle" class="t" font-size="11" font-weight="700" fill="{fg}">{_esc(it["delta"])}</text>')

    fy = height - 16
    parts.append(f'  <text x="28" y="{fy}" class="t" font-size="11" fill="{C_MUTED}">{_esc(footer_note)}</text>')
    parts.append("</svg>\n")
    return "\n".join(parts)


def render_terminal_bar_markdown(
    title: str,
    rows: list[dict[str, Any]],
    lang: str = "zh",
    bar_width: int = 24,
) -> str:
    """Render an instant Markdown + Unicode proportional bar comparison for chat/terminal output."""
    L = LABELS[lang]
    lines = [
        f"### {title}",
        "",
        f"| {L['metric']} | {L['before']} | {L['after']} | {L['delta']} |",
        "|---|---:|---:|---:|",
    ]
    for r in rows:
        b_txt = r.get("before_text") or _fmt_num(r.get("before_val", 0), r.get("unit", ""))
        a_txt = r.get("after_text") or _fmt_num(r.get("after_val", 0), r.get("unit", ""))
        lines.append(f"| {r['label']} | {b_txt} | **{a_txt}** | **{r.get('delta_text', '')}** |")

    lines.append("")
    lines.append("```text")
    for r in rows:
        b_val = float(r.get("before_val", 0))
        a_val = float(r.get("after_val", 0))
        max_v = max(b_val, a_val, 1e-9)
        b_n = max(1, int(round((b_val / max_v) * bar_width))) if b_val > 0 else 0
        a_n = max(1, int(round((a_val / max_v) * bar_width))) if a_val > 0 else 0
        b_txt = r.get("before_text") or _fmt_num(b_val, r.get("unit", ""))
        a_txt = r.get("after_text") or _fmt_num(a_val, r.get("unit", ""))
        lines.append(f"{r['label']}")
        lines.append(f"  {L['before']:<6} | {'█' * b_n}{'░' * (bar_width - b_n)} | {b_txt}")
        lines.append(f"  {L['after']:<6} | {'█' * a_n}{'░' * (bar_width - a_n)} | {a_txt}  ({r.get('delta_text', '')})")
    lines.append("```")
    return "\n".join(lines)


def render_minimal_html_summary(
    summary_svg: str,
    step_svgs: list[tuple[str, str]],
    generated_at: str,
    lang: str = "zh",
) -> str:
    """Render a minimal, zero-JS, zero-CDN standalone HTML summary report with embedded SVGs."""
    L = LABELS[lang]
    html_lang = "zh-CN" if lang == "zh" else "en"
    font = _font(lang)
    step_blocks = "\n".join(
        f'<section class="step-block"><h2>{_esc(st_title)}</h2><div class="svg-wrap">{svg}</div></section>'
        for st_title, svg in step_svgs
    )
    return f"""<!DOCTYPE html>
<html lang="{html_lang}">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{_esc(L["report_title"])}</title>
  <style>
    body {{ margin: 0; padding: 28px 18px 56px; background: #0b1120; color: #f8fafc; font-family: {font}; }}
    .wrap {{ max-width: 940px; margin: 0 auto; }}
    header {{ margin-bottom: 24px; border-bottom: 1px solid #334155; padding-bottom: 14px; }}
    h1 {{ margin: 0 0 6px; font-size: 1.5rem; }}
    .meta {{ color: #94a3b8; font-size: 0.88rem; }}
    .step-block {{ margin-top: 26px; }}
    h2 {{ font-size: 1.12rem; margin: 0 0 10px; color: #e2e8f0; }}
    .svg-wrap svg {{ width: 100%; height: auto; display: block; }}
  </style>
</head>
<body>
  <div class="wrap">
    <header>
      <h1>{_esc(L["report_title"])}</h1>
      <div class="meta">{_esc(L["report_generated"])}: {_esc(generated_at)} · {_esc(L["report_steps_done"])}: {len(step_svgs)}</div>
    </header>
    <section class="step-block">
      <div class="svg-wrap">{summary_svg}</div>
    </section>
    {step_blocks}
  </div>
</body>
</html>
"""


def write_svg(path: Path, svg_text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(svg_text, encoding="utf-8")
    return path
