#!/usr/bin/env python3
"""Single-entry zero-dependency Windows + WSL2 AI Agent auditor & Before/After CLI reporter.

Phases:
  1. --phase baseline : Read-only host & 7-Harness probe -> saves baseline.json (unless --stdout-only) + prints prioritized checklist.
  2. --phase step     : Re-probes one step -> prints Before-vs-After Markdown table + terminal bars.
  3. --phase summary  : Aggregates full Before-vs-After state -> prints Executive Summary Markdown table.

Strictly read-only against host configs (never modifies registry, PATH, files outside --out dir,
never reads API keys/tokens, and never auto-launches interactive agent CLIs).
"""

from __future__ import annotations

import sys

# Must be set BEFORE importing any stdlib or sibling modules so --stdout-only writes ZERO .pyc files
sys.dont_write_bytecode = True

import argparse
import json
import os
import platform
import re
import shutil
import statistics
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Ensure sibling import works regardless of cwd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import hf_common  # noqa: E402


def _fmt_num(val: float | int, unit: str = "") -> str:
    if isinstance(val, int) or float(val).is_integer():
        s = f"{int(round(float(val))):,}"
    elif abs(val) >= 100:
        s = f"{val:,.1f}"
    else:
        s = f"{val:,.2f}".rstrip("0").rstrip(".")
    return f"{s} {unit}".strip() if unit else s


def render_terminal_bar_markdown(
    title: str,
    rows: list[dict[str, Any]],
    lang: str = "zh",
    bar_width: int = 24,
) -> str:
    """Render an instant Markdown + Unicode proportional bar comparison for chat/terminal output."""
    zh = lang == "zh"
    l_metric = "对比维度" if zh else "Metric"
    l_before = "优化前" if zh else "Before"
    l_after = "优化后" if zh else "After"
    l_delta = "优化效果" if zh else "Impact"
    lines = [
        f"### {title}",
        "",
        f"| {l_metric} | {l_before} | {l_after} | {l_delta} |",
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
        lines.append(f"  {l_before:<6} | {'█' * b_n}{'░' * (bar_width - b_n)} | {b_txt}")
        lines.append(f"  {l_after:<6} | {'█' * a_n}{'░' * (bar_width - a_n)} | {a_txt}  ({r.get('delta_text', '')})")
    lines.append("```")
    return "\n".join(lines)

STEP_ORDER = [
    "step1_shell",
    "step2_search",
    "step3_encoding_git",
    "step4_uv_rules",
    "step5_wsl2",
    "step6_harnesses",
]

TEXT = {
    "zh": {
        "baseline_header": "本机 AI Agent 环境只读摸底摘要（优化前基线）",
        "os_label": "系统环境",
        "col_before": "优化前",
        "col_after": "优化后",
        "col_result": "对比结果",
        "wsl_not_installed": "未安装 WSL2",
        "wsl_unknown": "状态未知（wsl.exe 查询失败）",
        "wsl_stopped": "已安装（当前休眠，未强制唤醒；传 --wsl-distro --allow-wsl-wakeup 可主动探测）",
        "status_idle": "休眠未唤醒",
        "status_unknown": "状态未知",
        "status_na": "不适用",
        "detected_harnesses": "已识别到的本机 Harness",
        "none_detected": "未检测到主流桌面/CLI Harness 目录（仍可执行公共底座优化）",
        "col_priority": "优先级",
        "col_step": "步骤编号",
        "col_item": "优化模块",
        "col_status": "当前状态",
        "col_detail": "摸底实测现状",
        "col_action": "建议动作",
        "status_pass": "已达标",
        "status_warn": "待优化",
        "status_block": "高危阻断",
        "status_skip": "未安装跳过",
        "next_stop": "请向用户展示以上摘要与待优化清单，等用户明确批准要执行的步骤编号后再逐项落地；每完成一步可运行 `--phase step --step <步骤编号>` 输出该步命令行对比表。",
        "baseline_saved": "优化前基线已保存至",
        "baseline_stdout_only": "仅标准输出（严格零写入，未落盘文件）",
        "step_titles": {
            "step1_shell": "步骤 1（P0）：Shell 与沙箱底座（PowerShell 7 MSI）",
            "step2_search": "步骤 2（L1）：现代检索工具链（rg / fd + 长行截断）",
            "step3_encoding_git": "步骤 3（L1）：UTF-8 编码与 Git 提速卫生",
            "step4_uv_rules": "步骤 4（L1/L2）：极速包管理 uv 与精简执行规则",
            "step5_wsl2": "步骤 5（L3）：WSL2 隔离边界与 PATH 净化",
            "step6_harnesses": "步骤 6（七端专项）：已安装 Harness 针对性校验",
        },
        "step_subs": {
            "step1_shell": "核查系统级 MSI 版 PowerShell 7 与启动耗时，避开用户级 MSIX 沙箱 Error 5",
            "step2_search": "核查 rg / fd 与 .ripgreprc 长行截断，替代递归 PowerShell 扫描",
            "step3_encoding_git": "核查 PYTHONUTF8 与 Git 中文路径/长路径/文件缓存设置",
            "step4_uv_rules": "核查 uv 包管理器安装状态、缓存目录与精简 AGENTS.md 守则",
            "step5_wsl2": "核查 WSL2 发行版、/mnt 路径污染数量、原生 Linux 工具链与 bwrap 沙箱",
            "step6_harnesses": "仅针对本机实际检测到的 Harness 输出合规与风险对比",
        },
        "summary_title": "本机优化前后全景对比总结",
        "summary_sub": "基于同机优化前基线与优化后实时复测结果 · 零编造 · 零隐私泄露",
        "summary_footer": "由 scripts/audit.py 本地实测生成 · 不降模型 · 不降思考强度 · 不关闭沙箱",
        "metric_pwsh_msi": "系统级 PS7 MSI 就绪度",
        "metric_pwsh_ms": "PowerShell 启动耗时",
        "metric_search_tools": "现代检索栈达标项（rg/fd/截断）",
        "metric_search_ms": "目录扫描微基准耗时",
        "metric_enc_git": "UTF-8 与 Git 卫生达标项",
        "metric_uv_rules": "uv 与规则约束达标项",
        "metric_wsl_path": "WSL2 /mnt 路径污染条目",
        "metric_wsl_tools": "WSL2 原生工具链达标项",
        "metric_harness_ok": "已装 Harness 就绪项",
        "unit_items": "项",
        "unit_ms": "毫秒",
        "unit_entries": "条",
        "yes": "已就绪",
        "no": "缺失/异常",
        "delta_improved": "已改善",
        "delta_ready": "保持达标",
        "delta_pending": "待处理",
        "delta_regressed": "已回退",
        "delta_scope_changed": "范围变更",
        "delta_faster": "提速 {x}×",
        "delta_reduced": "减少 {n}",
        "delta_gained": "+{n} 项达标",
    },
    "en": {
        "baseline_header": "Local AI Agent Read-Only Baseline Audit (Before Optimization)",
        "os_label": "Operating System",
        "col_before": "Before",
        "col_after": "After",
        "col_result": "Result",
        "wsl_not_installed": "WSL2 not installed",
        "wsl_unknown": "Unknown (wsl.exe query failed)",
        "wsl_stopped": "Installed (stopped; zero-wakeup preserved, pass --wsl-distro --allow-wsl-wakeup to probe)",
        "status_idle": "Stopped (Zero-Wakeup)",
        "status_unknown": "Unknown",
        "status_na": "N/A",
        "detected_harnesses": "Detected Local Harnesses",
        "none_detected": "No major desktop/CLI Harness home detected (global foundation steps still apply)",
        "col_priority": "Priority",
        "col_step": "Step ID",
        "col_item": "Module",
        "col_status": "Status",
        "col_detail": "Measured Before State",
        "col_action": "Recommended Action",
        "status_pass": "Compliant",
        "status_warn": "Needs Fix",
        "status_block": "P0 Blocker",
        "status_skip": "Not Installed",
        "next_stop": "Present this summary and prioritized checklist to the user, and WAIT for explicit approval before applying any step. After each approved step, run `--phase step --step <STEP_ID>` to print its Before-vs-After CLI comparison table.",
        "baseline_saved": "Baseline snapshot saved to",
        "baseline_stdout_only": "stdout-only (strictly zero disk writes)",
        "step_svg_saved": "Step comparison SVG written to",
        "summary_svg_saved": "Summary comparison SVG written to",
        "summary_html_saved": "Minimal offline HTML summary written to",
        "step_titles": {
            "step1_shell": "Step 1 (P0): Shell & Sandbox Foundation (PowerShell 7 MSI)",
            "step2_search": "Step 2 (L1): Modern Search Toolchain (rg / fd + Line Truncation)",
            "step3_encoding_git": "Step 3 (L1): UTF-8 Encoding & Git Hygiene",
            "step4_uv_rules": "Step 4 (L1/L2): Fast Package Manager uv & Concise Rules",
            "step5_wsl2": "Step 5 (L3): WSL2 Isolation & PATH Hygiene",
            "step6_harnesses": "Step 6 (Per-Harness): Targeted Checks for Installed Harnesses",
        },
        "step_subs": {
            "step1_shell": "Verify system-wide MSI PowerShell 7 & spawn latency to avoid MSIX sandbox Error 5",
            "step2_search": "Verify rg / fd & .ripgreprc --max-columns to replace recursive PowerShell scans",
            "step3_encoding_git": "Verify PYTHONUTF8 and Git quotepath / longpaths / fscache settings",
            "step4_uv_rules": "Verify uv installation, cache settings, and concise AGENTS.md rules",
            "step5_wsl2": "Verify WSL2 distro /mnt PATH pollution count, native Linux CLI tools, and bwrap sandbox",
            "step6_harnesses": "Targeted readiness checks scoped strictly to Harnesses detected on this machine",
        },
        "summary_title": "Local Machine Before vs After Optimization Summary",
        "summary_sub": "Measured live on this workstation against baseline · Zero fabrication · Zero PII",
        "summary_footer": "Generated locally by scripts/audit.py · Zero model/reasoning/sandbox downgrade",
        "metric_pwsh_msi": "System-Wide PS7 MSI Readiness",
        "metric_pwsh_ms": "PowerShell Spawn Latency",
        "metric_search_tools": "Search Toolchain Checks (rg/fd/trunc)",
        "metric_search_ms": "Directory Scan Micro-Bench",
        "metric_enc_git": "UTF-8 & Git Hygiene Checks",
        "metric_uv_rules": "uv & Rules Checks",
        "metric_wsl_path": "WSL2 /mnt PATH Pollution Entries",
        "metric_wsl_tools": "WSL2 Native Toolchain Checks",
        "metric_harness_ok": "Installed Harness Readiness",
        "unit_items": "checks",
        "unit_ms": "ms",
        "unit_entries": "entries",
        "yes": "Ready",
        "no": "Missing/Risk",
        "delta_improved": "Improved",
        "delta_ready": "Compliant",
        "delta_pending": "Pending",
        "delta_regressed": "Regressed",
        "delta_scope_changed": "Scope Changed",
        "delta_faster": "{x}× faster",
        "delta_reduced": "-{n}",
        "delta_gained": "+{n} passed",
    },
}


def _run(cmd: list[str], timeout: int = 12) -> tuple[int, str, float]:
    t0 = time.perf_counter()
    try:
        p = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
        return p.returncode, (p.stdout or "").strip(), (time.perf_counter() - t0) * 1000.0
    except Exception as exc:
        return -1, str(exc), (time.perf_counter() - t0) * 1000.0


def _sanitize(text: str) -> str:
    home = str(Path.home())
    user = os.environ.get("USERNAME") or os.environ.get("USER") or ""
    out = text.replace(home, "<USER_HOME>")
    if user and len(user) >= 3:
        out = out.replace(user, "<USER>")
    return out


def probe_step1_shell() -> dict[str, Any]:
    pwsh = shutil.which("pwsh")
    ps5 = shutil.which("powershell")
    is_msix = bool(pwsh and "WindowsApps" in pwsh)
    is_msi = bool(pwsh and "Program Files\\PowerShell" in pwsh)
    has_codex = (Path.home() / ".codex").exists()
    version = ""
    latencies: list[float] = []
    target_bin = pwsh or ps5
    if target_bin:
        for _ in range(3):
            rc, out, ms = _run([target_bin, "-NoProfile", "-NonInteractive", "-Command", "$PSVersionTable.PSVersion.ToString()"])
            if rc == 0 and out:
                version = out.splitlines()[0].strip()
                latencies.append(ms)
    med_ms = round(statistics.median(latencies), 1) if latencies else 0.0
    score = (1 if is_msi else 0) + (1 if version.startswith("7.") and not is_msix else 0)
    return {
        "pwsh_found": bool(pwsh),
        "pwsh_install_type": "MSI" if is_msi else ("MSIX" if is_msix else ("OTHER" if pwsh else "MISSING")),
        "version": version or "N/A",
        "spawn_median_ms": med_ms,
        "checks_passed": score,
        "checks_total": 2,
        "blocker": is_msix or (has_codex and not bool(pwsh)),
    }


def probe_step2_search(repo_root: Path) -> dict[str, Any]:
    rg_path = shutil.which("rg")
    fd_path = shutil.which("fd")
    rg_per_user_winget = bool(rg_path and "AppData\\Local\\Microsoft\\WinGet" in rg_path)
    fd_per_user_winget = bool(fd_path and "AppData\\Local\\Microsoft\\WinGet" in fd_path)
    rg_cfg_env = hf_common.read_effective_env("RIPGREP_CONFIG_PATH").strip()
    rg_cfg_file = Path(rg_cfg_env) if rg_cfg_env else (Path.home() / ".ripgreprc")
    has_max_col = False
    if rg_cfg_file.exists():
        try:
            has_max_col = "--max-columns" in rg_cfg_file.read_text(encoding="utf-8", errors="replace")
        except OSError:
            pass

    # Micro-benchmark file listing on this repo (strictly read-only, deterministic)
    scan_ms = 0.0
    scan_tool = "python-fallback"
    if fd_path:
        times = []
        for _ in range(3):
            rc, _, ms = _run([fd_path, "--type", "f", ".", str(repo_root)])
            if rc == 0:
                times.append(ms)
        if times:
            scan_ms = round(statistics.median(times), 1)
            scan_tool = "fd"
    else:
        ps_bin = shutil.which("pwsh") or shutil.which("powershell")
        if ps_bin:
            times = []
            safe_root = str(repo_root).replace("'", "''")
            for _ in range(2):
                rc, _, ms = _run([ps_bin, "-NoProfile", "-Command", f"(Get-ChildItem -Recurse -File -LiteralPath '{safe_root}').Count"])
                if rc == 0:
                    times.append(ms)
            if times:
                scan_ms = round(statistics.median(times), 1)
                scan_tool = "Get-ChildItem"

    passed = int(bool(rg_path)) + int(bool(fd_path)) + int(has_max_col)
    return {
        "rg_found": bool(rg_path),
        "fd_found": bool(fd_path),
        "rg_per_user_winget_acl_risk": rg_per_user_winget,
        "fd_per_user_winget_acl_risk": fd_per_user_winget,
        "ripgreprc_max_columns": has_max_col,
        "scan_tool": scan_tool,
        "scan_median_ms": scan_ms,
        "checks_passed": passed,
        "checks_total": 3,
    }


def probe_step3_encoding_git() -> dict[str, Any]:
    py_utf8 = hf_common.read_effective_env("PYTHONUTF8").strip() == "1"
    git = shutil.which("git")
    git_vals: dict[str, str] = {}
    git_global_vals: dict[str, str] = {}
    if git:
        for k in ("core.quotepath", "core.longpaths", "core.fscache", "core.untrackedCache"):
            rc, out, _ = _run([git, "config", "--get", k])
            git_vals[k] = out.lower() if rc == 0 else ""
            rc_g, out_g, _ = _run([git, "config", "--global", "--get", k])
            git_global_vals[k] = out_g.lower() if rc_g == 0 else ""
    qp_ok = git_vals.get("core.quotepath") == "false"
    lp_ok = git_vals.get("core.longpaths") == "true"
    fc_ok = git_vals.get("core.fscache") == "true"
    uc_ok = git_vals.get("core.untrackedCache") == "true"
    passed = int(py_utf8) + int(qp_ok) + int(lp_ok) + int(fc_ok)
    return {
        "pythonutf8": py_utf8,
        "git_quotepath_false": qp_ok,
        "git_longpaths_true": lp_ok,
        "git_fscache_true": fc_ok,
        "git_untracked_cache_true": uc_ok,
        "git_global_vals": git_global_vals,
        "checks_passed": passed,
        "checks_total": 4,
    }


def probe_step4_uv_rules(target_repo: Path | None = None) -> dict[str, Any]:
    uv = shutil.which("uv")
    uv_ver = ""
    if uv:
        rc, out, _ = _run([uv, "--version"])
        if rc == 0:
            uv_ver = out.splitlines()[0].strip()
    uv_cache_env = hf_common.read_effective_env("UV_CACHE_DIR").strip()
    uv_cache_set = bool(uv_cache_env)

    if target_repo is not None:
        agents_md = target_repo / "AGENTS.md"
        agents_lines = len(agents_md.read_text(encoding="utf-8", errors="replace").splitlines()) if agents_md.exists() else 0
        agents_ok = 0 < agents_lines < 100
        dup_files = [name for name in ("GEMINI.md", "CODEBUDDY.md") if (target_repo / name).exists()]
        no_dup_rules = len(dup_files) == 0
        passed = int(bool(uv)) + int(uv_cache_set) + int(agents_ok) + int(no_dup_rules)
        return {
            "uv_found": bool(uv),
            "uv_version": uv_ver or "N/A",
            "uv_cache_dir_set": uv_cache_set,
            "target_repo_checked": True,
            "target_repo": _sanitize(str(target_repo)),
            "agents_md_lines": agents_lines,
            "agents_md_concise": agents_ok,
            "no_duplicate_rule_files": no_dup_rules,
            "duplicate_rule_files": dup_files,
            "checks_passed": passed,
            "checks_total": 4,
        }

    passed = int(bool(uv)) + int(uv_cache_set)
    return {
        "uv_found": bool(uv),
        "uv_version": uv_ver or "N/A",
        "uv_cache_dir_set": uv_cache_set,
        "target_repo_checked": False,
        "target_repo": "",
        "agents_md_lines": None,
        "agents_md_concise": None,
        "no_duplicate_rule_files": None,
        "duplicate_rule_files": [],
        "checks_passed": passed,
        "checks_total": 2,
    }


def _list_wsl_distros(running_only: bool = False) -> tuple[bool, list[str]]:
    wsl = shutil.which("wsl")
    if not wsl or platform.system() != "Windows":
        return True, []
    cmd = [wsl, "-l", "--running", "-q"] if running_only else [wsl, "-l", "-q"]
    try:
        p = subprocess.run(cmd, capture_output=True, timeout=8)
        if p.returncode != 0:
            return False, []
        raw = p.stdout
        txt = raw.decode("utf-16-le", errors="ignore") if b"\x00" in raw else raw.decode("utf-8", errors="ignore")
        return True, [ln.strip().lstrip("\ufeff") for ln in txt.splitlines() if ln.strip().lstrip("\ufeff")]
    except Exception:
        return False, []


def probe_step5_wsl2(wsl_distro: str = "", *, allow_wsl_wakeup: bool = False) -> dict[str, Any]:
    if not shutil.which("wsl") or platform.system() != "Windows":
        return {"installed": False, "query_ok": True, "probed": False, "distros": 0, "mnt_path_count": 0, "checks_passed": 0, "checks_total": 4}

    all_ok, all_distros = _list_wsl_distros(running_only=False)
    if not all_ok:
        return {"installed": None, "query_ok": False, "probed": False, "distros": 0, "mnt_path_count": 0, "checks_passed": 0, "checks_total": 4}
    if not all_distros:
        return {"installed": False, "query_ok": True, "probed": False, "distros": 0, "mnt_path_count": 0, "checks_passed": 0, "checks_total": 4}

    run_ok, running = _list_wsl_distros(running_only=True)
    if not run_ok:
        return {
            "installed": True,
            "query_ok": False,
            "probed": False,
            "distros": len(all_distros),
            "mnt_path_count": 0,
            "checks_passed": 0,
            "checks_total": 4,
        }

    target = wsl_distro or (running[0] if running else "")
    if not target or (target not in running and not allow_wsl_wakeup):
        return {
            "installed": True,
            "query_ok": True,
            "probed": False,
            "distros": len(all_distros),
            "mnt_path_count": 0,
            "checks_passed": 0,
            "checks_total": 4,
        }

    wsl = shutil.which("wsl") or "wsl"
    probe_sh = (
        'export PATH="$HOME/.local/bin:$PATH"\n'
        'mnt=$(printf "%s" "$PATH" | tr ":" "\\n" | grep -c "^/mnt/" || true)\n'
        'rg=$(command -v rg >/dev/null 2>&1 && echo 1 || echo 0)\n'
        'fd=$((command -v fd >/dev/null 2>&1 || command -v fdfind >/dev/null 2>&1) && echo 1 || echo 0)\n'
        'bw=$(command -v bwrap >/dev/null 2>&1 && echo 1 || echo 0)\n'
        'printf "%s|%s|%s|%s\\n" "$mnt" "$rg" "$fd" "$bw"\n'
    )
    try:
        p = subprocess.run(
            [wsl, "-d", target, "--", "bash", "-s"],
            input=probe_sh.encode("utf-8"),
            capture_output=True,
            timeout=12,
        )
        out2 = p.stdout.decode("utf-8", errors="replace").strip()
        rc2 = p.returncode
    except Exception:
        rc2, out2 = -1, ""

    if rc2 != 0 or "|" not in out2:
        return {
            "installed": True,
            "query_ok": False,
            "probed": False,
            "target_distro": "<wsl-distro>",
            "distros": len(all_distros),
            "mnt_path_count": 0,
            "checks_passed": 0,
            "checks_total": 4,
        }
    parts = out2.splitlines()[-1].strip().split("|")
    if len(parts) < 4 or not parts[0].isdigit() or not all(x in ("0", "1") for x in parts[1:4]):
        return {
            "installed": True,
            "query_ok": False,
            "probed": False,
            "target_distro": "<wsl-distro>",
            "distros": len(all_distros),
            "mnt_path_count": 0,
            "checks_passed": 0,
            "checks_total": 4,
        }
    mnt_cnt, has_rg, has_fd, has_bw = (int(x) for x in parts[:4])
    passed = int(mnt_cnt == 0) + has_rg + has_fd + has_bw
    return {
        "installed": True,
        "query_ok": True,
        "probed": True,
        "target_distro": "<wsl-distro>",
        "distros": len(all_distros),
        "mnt_path_count": mnt_cnt,
        "linux_rg": bool(has_rg),
        "linux_fd": bool(has_fd),
        "linux_bwrap": bool(has_bw),
        "checks_passed": passed,
        "checks_total": 4,
    }


def _strip_jsonc_simple(text: str) -> str:
    return hf_common.strip_jsonc_comments(text)


def probe_step6_harnesses() -> dict[str, Any]:
    """Detect installed Harnesses passively (directory/binary existence ONLY, zero secrets, never spawns interactive agent CLIs).

    Only counts Harnesses with verifiable local config checks in checks_passed/checks_total;
    GUI-only (ZCode) and passive static-only (Claude Code) are tracked in separate counters so
    they never distort runtime/config readiness scores.
    """
    home = Path.home()
    local_app = Path(os.environ.get("LOCALAPPDATA", home / "AppData" / "Local"))
    roaming_app = Path(os.environ.get("APPDATA", home / "AppData" / "Roaming"))
    detected: list[dict[str, Any]] = []

    checks = [
        ("codex", "OpenAI Codex", (home / ".codex").exists()),
        ("antigravity", "Google Antigravity", (home / ".gemini" / "antigravity").exists() or (local_app / "Programs" / "antigravity").exists()),
        ("dsh", "DeepSeek Harness (DSH)", (home / ".dsh").exists() or (roaming_app / "dsh-desktop" / "harness").exists() or bool(shutil.which("dsh"))),
        ("workbuddy", "WorkBuddy", (home / ".workbuddy").exists()),
        ("opencode", "OpenCode", (home / ".config" / "opencode").exists() or (roaming_app / "ai.opencode.desktop").exists() or bool(shutil.which("opencode"))),
        ("zcode", "ZCode", (home / ".zcode").exists()),
        ("claude-code", "Claude Code", (home / ".claude").exists()),
    ]
    pwsh = shutil.which("pwsh") or ""
    pwsh_msi_ok = "Program Files\\PowerShell" in pwsh
    py_utf8 = hf_common.read_effective_env("PYTHONUTF8").strip() == "1"

    ready_count = 0
    verifiable_count = 0
    verifiable_ids: list[str] = []
    static_only_count = 0
    static_only_ready_count = 0
    unverified_count = 0
    for hid, name, present in checks:
        if not present:
            continue
        if hid == "zcode":
            unverified_count += 1
            detected.append({"id": hid, "name": name, "status": "unverified_gui_only", "ready": False})
            continue
        if hid == "claude-code":
            static_only_count += 1
            st_ok = py_utf8 and (home / ".bashrc").is_file()
            if st_ok:
                static_only_ready_count += 1
            detected.append({"id": hid, "name": name, "status": "static_only_ready" if st_ok else "static_only_needs_fix", "ready": st_ok})
            continue

        verifiable_count += 1
        verifiable_ids.append(hid)
        ok = False
        if hid == "codex":
            ok = pwsh_msi_ok and (home / ".codex" / "config.toml").is_file()
        elif hid == "antigravity":
            acp = home / ".gemini" / "antigravity-acp"
            no_dup_gemini = not (home / ".gemini" / "GEMINI.md").is_file()
            ok = pwsh_msi_ok and no_dup_gemini and (not acp.exists() or not acp.is_symlink())
        elif hid == "dsh":
            dsh_perm = hf_common.sanitize_dsh_permission_mode(hf_common.read_effective_env("DSH_PERMISSION_MODE"))
            ok = dsh_perm not in ("unset", "danger-full-access")
        elif hid == "workbuddy":
            wb_s = home / ".workbuddy" / "settings.json"
            if wb_s.is_file():
                try:
                    wb_doc = json.loads(wb_s.read_text(encoding="utf-8"))
                    ov = wb_doc.get("skillOverrides") or {}
                    ok = not any(k in ov for k in ("windows-agent-preflight", "wsl2-agent-preflight", "windows-wsl-dual-track-routing", "windows-agent-toolchain-remediation"))
                except Exception:
                    ok = False
        elif hid == "opencode":
            oc_cfg = home / ".config" / "opencode" / "opencode.jsonc"
            sh_ok = True
            if oc_cfg.is_file():
                try:
                    oc_doc = hf_common.loads_jsonc(oc_cfg.read_text(encoding="utf-8", errors="replace"))
                    sh_val = str(oc_doc.get("shell", "")).strip().lower() if isinstance(oc_doc, dict) else ""
                    sh_ok = sh_val == "pwsh" or sh_val.endswith("\\pwsh.exe")
                except Exception:
                    sh_ok = False
            ok = pwsh_msi_ok and bool(shutil.which("opencode")) and sh_ok

        if ok:
            ready_count += 1
        detected.append({"id": hid, "name": name, "status": "ready" if ok else "needs_fix", "ready": ok})

    return {
        "detected": detected,
        "detected_count": len(detected),
        "verifiable_count": verifiable_count,
        "verifiable_ids": verifiable_ids,
        "static_only_count": static_only_count,
        "static_only_ready_count": static_only_ready_count,
        "unverified_count": unverified_count,
        "checks_passed": ready_count,
        "checks_total": verifiable_count,
    }


def collect_snapshot(
    repo_root: Path,
    wsl_distro: str = "",
    *,
    allow_wsl_wakeup: bool = False,
    target_repo: Path | None = None,
) -> dict[str, Any]:
    return {
        "schema_version": "1.2.0",
        "captured_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "os": f"{platform.system()} {platform.release()}",
        "steps": {
            "step1_shell": probe_step1_shell(),
            "step2_search": probe_step2_search(target_repo or repo_root),
            "step3_encoding_git": probe_step3_encoding_git(),
            "step4_uv_rules": probe_step4_uv_rules(target_repo),
            "step5_wsl2": probe_step5_wsl2(wsl_distro, allow_wsl_wakeup=allow_wsl_wakeup),
            "step6_harnesses": probe_step6_harnesses(),
        },
    }


def build_step_rows(step_id: str, before: dict[str, Any], after: dict[str, Any], lang: str) -> tuple[list[dict[str, Any]], str]:
    T = TEXT[lang]
    rows: list[dict[str, Any]] = []
    badge = T["delta_ready"]

    if step_id == "step1_shell":
        b_ok, a_ok = before["checks_passed"], after["checks_passed"]
        rows.append({
            "label": T["metric_pwsh_msi"],
            "before_val": b_ok,
            "after_val": a_ok,
            "before_text": f"{b_ok}/{before['checks_total']} ({before['pwsh_install_type']} {before['version']})",
            "after_text": f"{a_ok}/{after['checks_total']} ({after['pwsh_install_type']} {after['version']})",
            "delta_text": T["delta_gained"].format(n=a_ok - b_ok) if a_ok > b_ok else (T["delta_ready"] if a_ok == after["checks_total"] else T["delta_pending"]),
            "tone": "good" if a_ok >= after["checks_total"] else "neutral",
        })
        b_ms, a_ms = float(before["spawn_median_ms"]), float(after["spawn_median_ms"])
        ratio = round(b_ms / a_ms, 2) if a_ms > 0 and b_ms > a_ms * 1.05 else 0
        rows.append({
            "label": T["metric_pwsh_ms"],
            "before_val": b_ms,
            "after_val": a_ms,
            "unit": T["unit_ms"],
            "delta_text": T["delta_faster"].format(x=ratio) if ratio else T["delta_ready"],
            "tone": "good" if ratio or a_ms <= b_ms else "neutral",
        })
        badge = T["delta_improved"] if a_ok > b_ok or ratio else (T["delta_ready"] if a_ok == after["checks_total"] else T["delta_pending"])

    elif step_id == "step2_search":
        b_ok, a_ok = before["checks_passed"], after["checks_passed"]
        rows.append({
            "label": T["metric_search_tools"],
            "before_val": b_ok,
            "after_val": a_ok,
            "before_text": f"{b_ok}/{before['checks_total']} {T['unit_items']}",
            "after_text": f"{a_ok}/{after['checks_total']} {T['unit_items']}",
            "delta_text": T["delta_gained"].format(n=a_ok - b_ok) if a_ok > b_ok else (T["delta_ready"] if a_ok == after["checks_total"] else T["delta_pending"]),
            "tone": "good" if a_ok == after["checks_total"] else "neutral",
        })
        b_ms, a_ms = float(before["scan_median_ms"]), float(after["scan_median_ms"])
        ratio = round(b_ms / a_ms, 1) if a_ms > 0 and b_ms > a_ms * 1.1 else 0
        rows.append({
            "label": T["metric_search_ms"],
            "sub_label": f"{before['scan_tool']} → {after['scan_tool']}",
            "before_val": b_ms,
            "after_val": a_ms,
            "unit": T["unit_ms"],
            "delta_text": T["delta_faster"].format(x=ratio) if ratio else T["delta_ready"],
            "tone": "good" if ratio or a_ok == after["checks_total"] else "neutral",
        })
        badge = T["delta_improved"] if a_ok > b_ok or ratio else (T["delta_ready"] if a_ok == after["checks_total"] else T["delta_pending"])

    elif step_id == "step3_encoding_git":
        b_ok, a_ok = before["checks_passed"], after["checks_passed"]
        rows.append({
            "label": T["metric_enc_git"],
            "before_val": b_ok,
            "after_val": a_ok,
            "before_text": f"{b_ok}/{before['checks_total']} {T['unit_items']}",
            "after_text": f"{a_ok}/{after['checks_total']} {T['unit_items']}",
            "delta_text": T["delta_gained"].format(n=a_ok - b_ok) if a_ok > b_ok else (T["delta_ready"] if a_ok == after["checks_total"] else T["delta_pending"]),
            "tone": "good" if a_ok == after["checks_total"] else "neutral",
        })
        badge = T["delta_improved"] if a_ok > b_ok else (T["delta_ready"] if a_ok == after["checks_total"] else T["delta_pending"])

    elif step_id == "step4_uv_rules":
        b_ok, a_ok = before["checks_passed"], after["checks_passed"]
        rows.append({
            "label": T["metric_uv_rules"],
            "before_val": b_ok,
            "after_val": a_ok,
            "before_text": f"{b_ok}/{before['checks_total']} {T['unit_items']}",
            "after_text": f"{a_ok}/{after['checks_total']} {T['unit_items']}",
            "delta_text": T["delta_gained"].format(n=a_ok - b_ok) if a_ok > b_ok else (T["delta_ready"] if a_ok == after["checks_total"] else T["delta_pending"]),
            "tone": "good" if a_ok == after["checks_total"] else "neutral",
        })
        badge = T["delta_improved"] if a_ok > b_ok else (T["delta_ready"] if a_ok == after["checks_total"] else T["delta_pending"])

    elif step_id == "step5_wsl2":
        b_mnt, a_mnt = before.get("mnt_path_count", 0), after.get("mnt_path_count", 0)
        rows.append({
            "label": T["metric_wsl_path"],
            "before_val": b_mnt,
            "after_val": a_mnt,
            "unit": T["unit_entries"],
            "delta_text": T["delta_reduced"].format(n=b_mnt - a_mnt) if b_mnt > a_mnt else (T["delta_ready"] if a_mnt == 0 else T["delta_pending"]),
            "tone": "good" if a_mnt == 0 else "neutral",
        })
        b_ok, a_ok = before["checks_passed"], after["checks_passed"]
        rows.append({
            "label": T["metric_wsl_tools"],
            "before_val": b_ok,
            "after_val": a_ok,
            "before_text": f"{b_ok}/{before['checks_total']} {T['unit_items']}",
            "after_text": f"{a_ok}/{after['checks_total']} {T['unit_items']}",
            "delta_text": T["delta_gained"].format(n=a_ok - b_ok) if a_ok > b_ok else (T["delta_ready"] if a_ok == after["checks_total"] else T["delta_pending"]),
            "tone": "good" if a_ok == after["checks_total"] else "neutral",
        })
        badge = T["delta_improved"] if (b_mnt > a_mnt or a_ok > b_ok) else (T["delta_ready"] if a_ok == after["checks_total"] else T["delta_pending"])

    elif step_id == "step6_harnesses":
        b_ok, a_ok = before["checks_passed"], after["checks_passed"]
        b_tot = before.get("verifiable_count", before.get("checks_total", before.get("detected_count", 0)))
        a_tot = after.get("verifiable_count", after.get("checks_total", after.get("detected_count", 0)))
        b_ids = before.get("verifiable_ids")
        a_ids = after.get("verifiable_ids")
        scope_changed = (b_tot != a_tot) or (b_ids is not None and a_ids is not None and sorted(b_ids) != sorted(a_ids))
        if a_tot == 0 and b_tot == 0:
            rows.append({
                "label": T["metric_harness_ok"],
                "before_val": 0,
                "after_val": 0,
                "before_text": T["status_na"],
                "after_text": T["status_na"],
                "delta_text": T["status_na"],
                "tone": "neutral",
            })
            badge = T["status_na"]
        elif scope_changed:
            rows.append({
                "label": T["metric_harness_ok"],
                "before_val": b_ok,
                "after_val": a_ok,
                "before_text": f"{b_ok}/{b_tot} {T['unit_items']}",
                "after_text": f"{a_ok}/{a_tot} {T['unit_items']}",
                "delta_text": T["delta_scope_changed"],
                "tone": "neutral",
            })
            badge = T["delta_scope_changed"]
        else:
            if a_ok > b_ok:
                delta_text = T["delta_gained"].format(n=a_ok - b_ok)
                badge = T["delta_improved"]
                tone = "good"
            elif a_ok < b_ok:
                delta_text = T["delta_regressed"]
                badge = T["delta_regressed"]
                tone = "warn"
            elif a_tot > 0 and a_ok >= a_tot:
                delta_text = T["delta_ready"]
                badge = T["delta_ready"]
                tone = "good"
            else:
                delta_text = T["delta_pending"]
                badge = T["delta_pending"]
                tone = "neutral"
            rows.append({
                "label": T["metric_harness_ok"],
                "before_val": b_ok,
                "after_val": a_ok,
                "before_text": f"{b_ok}/{b_tot} {T['unit_items']}",
                "after_text": f"{a_ok}/{a_tot} {T['unit_items']}",
                "delta_text": delta_text,
                "tone": tone,
            })

    return rows, badge


def run_baseline(
    repo_root: Path,
    out_path: Path | None,
    lang: str,
    wsl_distro: str = "",
    *,
    stdout_only: bool = False,
    allow_wsl_wakeup: bool = False,
    target_repo: Path | None = None,
) -> None:
    T = TEXT[lang]
    snap = collect_snapshot(repo_root, wsl_distro=wsl_distro, allow_wsl_wakeup=allow_wsl_wakeup, target_repo=target_repo)
    if not stdout_only and out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(snap, indent=2, ensure_ascii=False), encoding="utf-8")

    st = snap["steps"]
    harnesses = st["step6_harnesses"]["detected"]
    h_str = ", ".join(h["name"] for h in harnesses) if harnesses else T["none_detected"]

    print(f"## {T['baseline_header']}\n")
    print(f"- **{T['os_label']}**: `{snap['os']}`")
    print(f"- **{T['detected_harnesses']}**: {h_str}")
    if stdout_only or out_path is None:
        print(f"- **{T['baseline_saved']}**: {T['baseline_stdout_only']}\n")
    else:
        print(f"- **{T['baseline_saved']}**: `{_sanitize(str(out_path))}`\n")
    print(f"| {T['col_priority']} | {T['col_step']} | {T['col_item']} | {T['col_status']} | {T['col_detail']} |")
    print("|---|---|---|---|---|")

    prio_map = {
        "step1_shell": "P0",
        "step2_search": "L1",
        "step3_encoding_git": "L1",
        "step4_uv_rules": "L1/L2",
        "step5_wsl2": "L3",
        "step6_harnesses": "L1",
    }
    for sid in STEP_ORDER:
        d = st[sid]
        if sid == "step5_wsl2" and not d.get("query_ok", True):
            status = T["status_unknown"]
            detail = T["wsl_unknown"]
        elif sid == "step5_wsl2" and not d.get("installed"):
            status = T["status_skip"]
            detail = T["wsl_not_installed"]
        elif sid == "step5_wsl2" and not d.get("probed"):
            status = T["status_idle"]
            detail = T["wsl_stopped"]
        elif sid == "step6_harnesses" and d["checks_total"] == 0:
            status = T["status_na"]
            detail = T["status_na"]
        elif sid == "step1_shell" and d.get("blocker"):
            status = T["status_block"]
            detail = f"{d['pwsh_install_type']} {d['version']} ({d['spawn_median_ms']} ms)"
        elif d["checks_passed"] >= d["checks_total"]:
            status = T["status_pass"]
            detail = f"{d['checks_passed']}/{d['checks_total']} {T['unit_items']}"
        else:
            status = T["status_warn"]
            detail = f"{d['checks_passed']}/{d['checks_total']} {T['unit_items']}"
        print(f"| **{prio_map[sid]}** | `{sid}` | {T['step_titles'][sid]} | {status} | {detail} |")

    print(f"\n> {T['next_stop']}")


def run_step(
    repo_root: Path,
    step_id: str,
    baseline_path: Path,
    lang: str,
    wsl_distro: str = "",
    *,
    target_repo: Path | None = None,
) -> None:
    if step_id not in STEP_ORDER:
        raise SystemExit(f"Unknown --step '{step_id}'. Expected one of: {', '.join(STEP_ORDER)}")
    if not baseline_path.is_file():
        raise SystemExit(
            f"Baseline file not found: {_sanitize(str(baseline_path))}. "
            f"Run first: python -B -X utf8 scripts/audit.py --phase baseline --out ./local-audit/baseline.json --lang {lang}"
        )
    T = TEXT[lang]
    baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
    current = collect_snapshot(repo_root, wsl_distro=wsl_distro, target_repo=target_repo)

    before = baseline["steps"][step_id]
    after = current["steps"][step_id]
    rows, badge = build_step_rows(step_id, before, after, lang)

    out_dir = baseline_path.parent
    (out_dir / f"{step_id}_after.json").write_text(json.dumps(after, indent=2, ensure_ascii=False), encoding="utf-8")

    print(render_terminal_bar_markdown(T["step_titles"][step_id], rows, lang=lang))


def run_summary(
    repo_root: Path,
    baseline_path: Path,
    lang: str,
    wsl_distro: str = "",
    *,
    target_repo: Path | None = None,
) -> None:
    if not baseline_path.is_file():
        raise SystemExit(
            f"Baseline file not found: {_sanitize(str(baseline_path))}. "
            f"Run first: python -B -X utf8 scripts/audit.py --phase baseline --out ./local-audit/baseline.json --lang {lang}"
        )
    T = TEXT[lang]
    baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
    current = collect_snapshot(repo_root, wsl_distro=wsl_distro, target_repo=target_repo)

    summary_items: list[dict[str, Any]] = []

    for sid in STEP_ORDER:
        b = baseline["steps"][sid]
        a = current["steps"][sid]
        if sid == "step5_wsl2" and (not a.get("installed") or not a.get("probed")):
            continue
        rows, badge = build_step_rows(sid, b, a, lang)
        first = rows[0]
        summary_items.append({
            "step": T["step_titles"][sid].split("：", 1)[-1].split(": ", 1)[-1],
            "before": first.get("before_text") or f"{first['before_val']} {first.get('unit', '')}".strip(),
            "after": first.get("after_text") or f"{first['after_val']} {first.get('unit', '')}".strip(),
            "delta": badge,
            "tone": "good" if badge in (T["delta_improved"], T["delta_ready"]) else "neutral",
        })

    print(f"## {T['summary_title']}\n")
    print(f"| {T['col_item']} | {T['col_before']} | {T['col_after']} | {T['col_result']} |")
    print("|---|---|---|---|")
    for it in summary_items:
        print(f"| {it['step']} | {it['before']} | **{it['after']}** | **{it['delta']}** |")


def main() -> None:
    parser = argparse.ArgumentParser(description="Windows + WSL2 AI Agent read-only auditor & Before/After CLI reporter")
    parser.add_argument("--phase", choices=["baseline", "step", "summary"], required=True)
    parser.add_argument("--step", default="", help="Step ID for --phase step")
    parser.add_argument("--lang", choices=["zh", "en"], default="zh")
    parser.add_argument("--out", default="./local-audit/baseline.json", help="Baseline JSON output path (--phase baseline)")
    parser.add_argument("--stdout-only", action="store_true", help="Strictly zero disk writes on --phase baseline (print summary to stdout only)")
    parser.add_argument("--baseline", default="./local-audit/baseline.json", help="Baseline JSON path (--phase step/summary)")
    parser.add_argument("--wsl-distro", default="", help="Optional running WSL2 distro name to probe (preserves zero-wakeup unless --allow-wsl-wakeup)")
    parser.add_argument("--allow-wsl-wakeup", action="store_true", help="Opt-in: allow probing a stopped --wsl-distro")
    parser.add_argument("--target-repo", type=Path, default=None, help="Optional path to your own project repository to audit AGENTS.md and duplicate rule files")
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parent.parent
    target_repo = args.target_repo.resolve() if args.target_repo is not None else None
    if args.phase == "baseline":
        out_p = None if args.stdout_only else Path(args.out).resolve()
        run_baseline(
            repo_root,
            out_p,
            args.lang,
            wsl_distro=args.wsl_distro,
            stdout_only=args.stdout_only,
            allow_wsl_wakeup=args.allow_wsl_wakeup,
            target_repo=target_repo,
        )
    elif args.phase == "step":
        run_step(repo_root, args.step, Path(args.baseline).resolve(), args.lang, wsl_distro=args.wsl_distro, target_repo=target_repo)
    else:
        run_summary(repo_root, Path(args.baseline).resolve(), args.lang, wsl_distro=args.wsl_distro, target_repo=target_repo)


if __name__ == "__main__":
    main()
