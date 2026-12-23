#!/usr/bin/env python3
"""Unified 3-Stage CLI for EarthSeek/harness-foundry (v2.6).

Product surface designed for both humans and lightweight AI agents:
  1. diagnose  — Strictly zero-write host & 7-Harness capability probe
  2. plan      — Strictly zero-write progressive plan (--tier all|p0|user|admin|wsl2|harnesses)
                 with exact check/dry-run, apply, rollback, and post-step verify commands
  3. verify    — Local non-mutating verification (--backend local)

Safety invariants:
  - Strictly ZERO disk writes unless `--out` (diagnose) is explicitly passed.
  - Zero WSL cold-starts, zero credential/PII output, zero model/sandbox/Defender downgrades.
  - Pure Python 3.10+ stdlib; thin façade reusing `audit.py`, `reconcile.py`, and `hf_common.py`.
"""

from __future__ import annotations

import sys

# Must be set BEFORE importing any stdlib or sibling modules so default commands write ZERO .pyc files
sys.dont_write_bytecode = True

import argparse
import json
import os
import platform
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import audit  # noqa: E402
import hf_common  # noqa: E402
import reconcile  # noqa: E402

try:
    import winreg
except ImportError:  # Non-Windows CI / unit-test import safety
    winreg = None  # type: ignore[assignment]

PLAYBOOKS_PATH = REPO_ROOT / "data" / "playbooks" / "optimization-playbooks.json"

UI: dict[str, dict[str, str]] = {
    "zh": {
        "diag_title": "Harness Foundry — 阶段 1：只读诊断（Diagnose）",
        "plan_title": "Harness Foundry — 阶段 2：递进式规划与干跑（Plan / Dry-Run）",
        "verify_title": "Harness Foundry — 阶段 3：本地验证（Verify）",
        "os_lbl": "系统环境",
        "ram_lbl": "物理内存",
        "harnesses_lbl": "已识别 Harness",
        "none": "无",
        "tier_col": "层级",
        "step_col": "模块",
        "status_col": "现状",
        "uac_col": "管理员",
        "detail_col": "详情",
        "uac_no": "免 UAC",
        "uac_yes": "需 1 次 UAC",
        "uac_wsl": "WSL 内",
        "ok": "已达标",
        "need": "待优化",
        "block": "P0 阻断",
        "skip": "跳过/未安装",
        "idle": "已休眠（零唤醒）",
        "next_diag": "下一步（严格零改动）：选定层级查看精确命令与回滚方案，例如 `python -B -X utf8 scripts/hf.py plan --tier user --lang zh`（免 UAC 优先）或 `--tier all`；**暂停并等待用户确认后再做任何修改**。",
        "next_plan": "请勾选你想执行的条目或层级（推荐先做免 UAC 的 `user` 层），严禁未经用户批准直接修改宿主机配置；执行完任一步后可用 `scripts/audit.py --phase step` 查看命令行前后对比表，或用 `scripts/hf.py verify --backend local` 做本地验证。",
        "no_items": "当前筛选层级下无待优化项，状态已达标。",
        "check_lbl": "预检/干跑",
        "apply_lbl": "落地操作",
        "rollback_lbl": "精确回滚",
        "verify_lbl": "验收命令",
    },
    "en": {
        "diag_title": "Harness Foundry — Stage 1: Read-Only Diagnose",
        "plan_title": "Harness Foundry — Stage 2: Progressive Plan / Dry-Run",
        "verify_title": "Harness Foundry — Stage 3: Local Verify",
        "os_lbl": "Environment",
        "ram_lbl": "Physical RAM",
        "harnesses_lbl": "Detected Harnesses",
        "none": "None",
        "tier_col": "Tier",
        "step_col": "Module",
        "status_col": "Status",
        "uac_col": "Privilege",
        "detail_col": "Detail",
        "uac_no": "Zero-UAC",
        "uac_yes": "1x UAC",
        "uac_wsl": "Inside WSL",
        "ok": "Ready",
        "need": "Needs Action",
        "block": "P0 Blocker",
        "skip": "Skipped / Absent",
        "idle": "Stopped (Zero-Wakeup)",
        "next_diag": "Next (strictly zero mutations): inspect exact commands & rollbacks via `python -B -X utf8 scripts/hf.py plan --tier user --lang en` (zero-UAC first) or `--tier all`; **STOP and wait for user selection before modifying anything**.",
        "next_plan": "Let the user choose which tier/items to apply (start with zero-UAC `user` tier if unsure). Never mutate host configs without approval; after each step run `scripts/audit.py --phase step` for CLI Before/After tables or `scripts/hf.py verify --backend local`.",
        "no_items": "No pending optimization items in the selected tier; workstation is already clean.",
        "check_lbl": "Check / Dry-Run",
        "apply_lbl": "Apply",
        "rollback_lbl": "Rollback",
        "verify_lbl": "Verify",
    },
}


def get_windows_edition_info() -> dict[str, Any]:
    """Read Windows EditionID, CurrentBuild, UBR, DisplayVersion passively from HKLM (zero admin)."""
    info: dict[str, Any] = {
        "os": f"{platform.system()} {platform.release()}",
        "edition_id": "",
        "display_version": "",
        "build": "",
        "ubr": "",
        "build_ubr": "",
        "total_ram_gb": None,
    }
    if os.name == "nt":
        if winreg is not None:
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion") as k:
                    for reg_k, dst_k in (
                        ("EditionID", "edition_id"),
                        ("DisplayVersion", "display_version"),
                        ("CurrentBuild", "build"),
                        ("UBR", "ubr"),
                    ):
                        try:
                            v, _ = winreg.QueryValueEx(k, reg_k)
                            info[dst_k] = str(v)
                        except OSError:
                            pass
            except OSError:
                pass
        if info["build"] and info["ubr"]:
            info["build_ubr"] = f"{info['build']}.{info['ubr']}"
    info["total_ram_gb"] = _get_total_ram_gb()
    return info


def _get_total_ram_gb() -> float | None:
    """Return total physical RAM in GB using pure stdlib (no subprocess spawn)."""
    if os.name == "nt":
        try:
            import ctypes

            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_uint32),
                    ("dwMemoryLoad", ctypes.c_uint32),
                    ("ullTotalPhys", ctypes.c_uint64),
                    ("ullAvailPhys", ctypes.c_uint64),
                    ("ullTotalPageFile", ctypes.c_uint64),
                    ("ullAvailPageFile", ctypes.c_uint64),
                    ("ullTotalVirtual", ctypes.c_uint64),
                    ("ullAvailVirtual", ctypes.c_uint64),
                    ("ullAvailExtendedVirtual", ctypes.c_uint64),
                ]

            st = MEMORYSTATUSEX()
            st.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            if kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
                return round(st.ullTotalPhys / (1024**3), 1)
        except Exception:
            return None
    else:
        try:
            meminfo = Path("/proc/meminfo").read_text(encoding="utf-8", errors="ignore")
            m = re.search(r"^MemTotal:\s+(\d+)\s+kB", meminfo, re.M)
            if m:
                return round(int(m.group(1)) / (1024**2), 1)
        except OSError:
            return None
    return None


def _load_playbooks() -> dict[str, dict[str, Any]]:
    if not PLAYBOOKS_PATH.is_file():
        return {}
    doc = json.loads(PLAYBOOKS_PATH.read_text(encoding="utf-8"))
    return {item["id"]: item for item in doc.get("items", []) if "id" in item}


def build_progressive_plan(
    snap: dict[str, Any],
    plan_report: dict[str, Any],
    *,
    tier: str = "all",
    lang: str = "zh",
    target_repo: Path | None = None,
) -> list[dict[str, Any]]:
    """Build deterministic, tier-scoped, zero-hallucination action items for humans & lightweight agents."""
    st = snap["steps"]
    pb = _load_playbooks()
    items: list[dict[str, Any]] = []
    zh = lang == "zh"
    diag_suffix = f' --target-repo "{target_repo}"' if target_repo is not None else ""
    diag_verify = f"python -B -X utf8 scripts/hf.py diagnose --lang {lang}{diag_suffix}"
    detected_ids = {h.get("id") for h in st.get("step6_harnesses", {}).get("detected", [])}
    codex_detected = "codex" in detected_ids or (Path.home() / ".codex").exists()

    def pb_txt(pid: str, field: str, fallback: str) -> str:
        it = pb.get(pid, {})
        return str(it.get(f"{field}_{'zh' if zh else 'en'}") or it.get(field) or fallback)

    # 1. Step 1 (P0 / admin): System-wide PowerShell 7.6.10 LTS MSI (WinGet wix installer-type locked)
    s1 = st["step1_shell"]
    if s1["checks_passed"] < s1["checks_total"]:
        items.append({
            "id": "step1_shell",
            "tier": "p0",
            "also_tiers": ["admin"],
            "priority": "P0",
            "requires_admin": True,
            "manual_confirmation_required": False,
            "title": pb_txt("WIN-P0-01", "title", "System-wide PowerShell 7.6.10 LTS (MSI)"),
            "why": pb_txt("WIN-P0-01", "why", "Per-user MSIX pwsh triggers Error 5 inside Windows sandboxes."),
            "check_cmd": "Get-Command pwsh -All | Select-Object Source, Version",
            "apply_cmd": (
                "winget install --id Microsoft.PowerShell --version 7.6.10.0 --source winget "
                "--installer-type wix --scope machine --accept-source-agreements --accept-package-agreements"
            ),
            "rollback": pb_txt("WIN-P0-01", "rollback", "Uninstall PowerShell 7.6.10 MSI and reinstall MSIX if needed."),
            "verify_cmd": diag_verify,
        })

    # 2. Step 3 (user, Zero-UAC): UTF-8 & Git hygiene (state-merging; sets core.fscache; avoids global core.fsmonitor per EV-CX01)
    s3 = st["step3_encoding_git"]
    if s3["checks_passed"] < s3["checks_total"]:
        step3_apply = "\n".join([
            "$homeDir = if ($env:USERPROFILE) { $env:USERPROFILE } else { $HOME }",
            "$stFile = Join-Path $homeDir '.hf-state-step3_encoding_git.json'",
            "$persistUser = ($env:OS -eq 'Windows_NT' -and $env:HF_PROCESS_ENV_ONLY -ne '1')",
            "$prev = if (Test-Path -LiteralPath $stFile) { [System.IO.File]::ReadAllText($stFile, [System.Text.Encoding]::UTF8) | ConvertFrom-Json } else { $null }",
            "$gitMap = @{}",
            "if ($null -ne $prev -and $null -ne $prev.changed_git) {",
            "  foreach ($g in @($prev.changed_git)) {",
            "    if ($null -ne $g -and $g.key) { $gitMap[[string]$g.key] = @{key=[string]$g.key; existed=[bool]$g.existed; orig=([string]$g.orig)} }",
            "  }",
            "}",
            "$envMap = @{}",
            "if ($null -ne $prev -and $null -ne $prev.changed_env) {",
            "  foreach ($ev in @($prev.changed_env)) {",
            "    if ($null -ne $ev -and $ev.key) { $envMap[[string]$ev.key] = @{key=[string]$ev.key; user_changed=[bool]$ev.user_changed; orig_user=$ev.orig_user; proc_changed=[bool]$ev.proc_changed; orig_proc=$ev.orig_proc} }",
            "  }",
            "}",
            "foreach ($p in @(@{k='core.fscache';v='true'},@{k='core.untrackedCache';v='true'},@{k='core.longpaths';v='true'},@{k='core.quotepath';v='false'})) {",
            "  $orig = git config --global --get $p.k 2>$null",
            "  $existed = ($LASTEXITCODE -eq 0)",
            "  if (-not ($existed -and (([string]$orig).Trim().ToLower() -eq $p.v))) {",
            "    if (-not $gitMap.ContainsKey($p.k)) { $gitMap[$p.k] = @{key=$p.k; existed=$existed; orig=([string]$orig)} }",
            "    git config --global $p.k $p.v",
            "  }",
            "}",
            "foreach ($e in @(@{k='PYTHONUTF8';v='1'},@{k='PYTHONIOENCODING';v='utf-8'})) {",
            "  $ou = if ($persistUser) { [Environment]::GetEnvironmentVariable($e.k,'User') } else { $null }",
            "  $op = [Environment]::GetEnvironmentVariable($e.k,'Process')",
            "  $nu = ($persistUser -and $ou -ne $e.v)",
            "  $np = ($op -ne $e.v)",
            "  if ($nu -or $np) {",
            "    if ($envMap.ContainsKey($e.k)) {",
            "      $rec = $envMap[$e.k]",
            "      if ($nu -and -not $rec.user_changed) { $rec.user_changed = $true; $rec.orig_user = $ou }",
            "      if ($np -and -not $rec.proc_changed) { $rec.proc_changed = $true; $rec.orig_proc = $op }",
            "    } else {",
            "      $envMap[$e.k] = @{key=$e.k; user_changed=$nu; orig_user=$ou; proc_changed=$np; orig_proc=$op}",
            "    }",
            "    if ($nu) { [Environment]::SetEnvironmentVariable($e.k,$e.v,'User') }",
            "    if ($np) { [Environment]::SetEnvironmentVariable($e.k,$e.v,'Process') }",
            "  }",
            "}",
            "if ($null -ne $prev -or $gitMap.Count -gt 0 -or $envMap.Count -gt 0) {",
            "  [System.IO.File]::WriteAllText($stFile, (@{changed_git=@($gitMap.Values); changed_env=@($envMap.Values)} | ConvertTo-Json -Depth 4), (New-Object System.Text.UTF8Encoding($false)))",
            "}",
        ])
        step3_rollback = "\n".join([
            "$homeDir = if ($env:USERPROFILE) { $env:USERPROFILE } else { $HOME }",
            "$stFile = Join-Path $homeDir '.hf-state-step3_encoding_git.json'",
            "$persistUser = ($env:OS -eq 'Windows_NT' -and $env:HF_PROCESS_ENV_ONLY -ne '1')",
            "if (Test-Path -LiteralPath $stFile) {",
            "  $st = [System.IO.File]::ReadAllText($stFile, [System.Text.Encoding]::UTF8) | ConvertFrom-Json",
            "  foreach ($g in @($st.changed_git)) {",
            "    if ($null -eq $g -or -not $g.key) { continue }",
            "    if ($g.existed) { git config --global $g.key $g.orig } else { git config --global --unset $g.key }",
            "  }",
            "  foreach ($e in @($st.changed_env)) {",
            "    if ($null -eq $e -or -not $e.key) { continue }",
            "    if ($e.user_changed -and $persistUser) {",
            "      $uVal = if ($null -eq $e.orig_user) { [NullString]::Value } else { [string]$e.orig_user }",
            "      [Environment]::SetEnvironmentVariable($e.key, $uVal, 'User')",
            "    }",
            "    if ($e.proc_changed) {",
            "      if ($null -eq $e.orig_proc) {",
            "        [Environment]::SetEnvironmentVariable($e.key, [NullString]::Value, 'Process')",
            "        Remove-Item ('Env:' + $e.key) -ErrorAction SilentlyContinue",
            "      } else {",
            "        [Environment]::SetEnvironmentVariable($e.key, [string]$e.orig_proc, 'Process')",
            "      }",
            "    }",
            "  }",
            "  Remove-Item -LiteralPath $stFile -Force -ErrorAction SilentlyContinue",
            "}",
        ])
        step3_why = (
            "先记录原值再设置 Git 缓存与 UTF-8 编码（重复执行时保留首次原值并只合并新增改动），回滚仅撤销本次实际改动项并使用 [NullString]::Value 彻底清理原值为 null 的环境变量；"
            "不默认全局开启 core.fsmonitor（EV-CX01 实测其会在 Codex Windows 沙箱报命名管道错误，非 Codex 仓库可按需 repo-local 开启）。"
            if zh
            else (
                "Records original values before setting Git cache and UTF-8 encoding (merges on re-apply without overwriting first originals); rollback reverts only modified keys and uses [NullString]::Value for originally null env vars; "
                "intentionally omits global core.fsmonitor=true (EV-CX01: breaks inside Codex Windows sandbox; opt-in repo-local on non-Codex repos)."
            )
        )
        items.append({
            "id": "step3_encoding_git",
            "tier": "user",
            "also_tiers": [],
            "priority": "L1",
            "requires_admin": False,
            "manual_confirmation_required": False,
            "title": pb_txt("WIN-L1-02", "title", "UTF-8 Encoding & Git Cache Hygiene"),
            "why": step3_why,
            "check_cmd": "git config --global --get-regexp 'core\\.(fscache|untrackedCache|longpaths|quotepath)'",
            "apply_cmd": step3_apply,
            "rollback": step3_rollback,
            "verify_cmd": diag_verify,
        })

    # 3. Step 2 (user + optional admin mirror): rg / fd / .ripgreprc (state-merging + backup + append-only + pre-rollback SHA-256 guard)
    s2 = st["step2_search"]
    if s2["checks_passed"] < s2["checks_total"]:
        step2_lines = [
            "$homeDir = if ($env:USERPROFILE) { $env:USERPROFILE } else { $HOME }",
            "$stFile = Join-Path $homeDir '.hf-state-step2_search.json'",
            "$persistUser = ($env:OS -eq 'Windows_NT' -and $env:HF_PROCESS_ENV_ONLY -ne '1')",
            "$prev = if (Test-Path -LiteralPath $stFile) { [System.IO.File]::ReadAllText($stFile, [System.Text.Encoding]::UTF8) | ConvertFrom-Json } else { $null }",
            "$installedPkgs = @()",
            "if ($null -ne $prev -and $null -ne $prev.installed_pkgs) { foreach ($pk in @($prev.installed_pkgs)) { if ($pk -and -not ($installedPkgs -contains [string]$pk)) { $installedPkgs += [string]$pk } } }",
            "$rgCfgMod = [bool]($null -ne $prev -and $prev.rg_cfg_mod)",
            "$rgCfgExisted = [bool]($null -ne $prev -and $prev.rg_cfg_existed)",
            "$rgCfgPath = if ($null -ne $prev -and $prev.rg_cfg_path) { [string]$prev.rg_cfg_path } else { '' }",
            "$rgCfgBak = if ($null -ne $prev -and $prev.rg_cfg_bak) { [string]$prev.rg_cfg_bak } else { '' }",
            "$rgPostSha = if ($null -ne $prev -and $prev.rg_post_sha256) { [string]$prev.rg_post_sha256 } else { '' }",
            "$rgUserEdited = [bool]($null -ne $prev -and $prev.rg_user_edited)",
            "$rgEnvUserMod = [bool]($null -ne $prev -and $prev.rg_env_user_mod)",
            "$rgEnvProcMod = [bool]($null -ne $prev -and $prev.rg_env_proc_mod)",
            "$origUserRgEnv = if ($rgEnvUserMod) { $prev.orig_user_rg_env } else { $null }",
            "$origProcRgEnv = if ($rgEnvProcMod) { $prev.orig_proc_rg_env } else { $null }",
        ]
        if not s2.get("rg_found"):
            step2_lines.extend([
                "winget install --id BurntSushi.ripgrep.MSVC --accept-source-agreements --accept-package-agreements",
                "if ($LASTEXITCODE -eq 0 -and -not ($installedPkgs -contains 'BurntSushi.ripgrep.MSVC')) { $installedPkgs += 'BurntSushi.ripgrep.MSVC' }",
            ])
        if not s2.get("fd_found"):
            step2_lines.extend([
                "winget install --id sharkdp.fd --accept-source-agreements --accept-package-agreements",
                "if ($LASTEXITCODE -eq 0 -and -not ($installedPkgs -contains 'sharkdp.fd')) { $installedPkgs += 'sharkdp.fd' }",
            ])
        if not s2.get("ripgreprc_max_columns"):
            step2_lines.extend([
                "$curUserRgEnv = if ($persistUser) { [Environment]::GetEnvironmentVariable('RIPGREP_CONFIG_PATH','User') } else { $null }",
                "$curProcRgEnv = [Environment]::GetEnvironmentVariable('RIPGREP_CONFIG_PATH','Process')",
                "if (-not $rgCfgPath) {",
                "  $rgCfgPath = if ($curProcRgEnv) { $curProcRgEnv } elseif ($curUserRgEnv) { $curUserRgEnv } else { Join-Path $homeDir '.ripgreprc' }",
                "  $rgCfgBak = $rgCfgPath + '.hf-bak'",
                "  $rgCfgExisted = Test-Path -LiteralPath $rgCfgPath",
                "}",
                "if ($rgCfgMod -and $rgPostSha -and (Test-Path -LiteralPath $rgCfgPath)) {",
                "  if ((Get-FileHash -LiteralPath $rgCfgPath -Algorithm SHA256).Hash -ne $rgPostSha) { $rgUserEdited = $true }",
                "}",
                "if (Test-Path -LiteralPath $rgCfgPath) {",
                "  $curTxt = [System.IO.File]::ReadAllText($rgCfgPath, [System.Text.Encoding]::UTF8)",
                "  $addLines = @()",
                "  if ($curTxt -notmatch '(?m)^\\s*--max-columns\\b') { $addLines += '--max-columns=150' }",
                "  if ($curTxt -notmatch '(?m)^\\s*--max-columns-preview\\b') { $addLines += '--max-columns-preview' }",
                "  if ($curTxt -notmatch '(?m)^\\s*--smart-case\\b') { $addLines += '--smart-case' }",
                "  if ($addLines.Count -gt 0) {",
                "    if ($rgCfgExisted -and -not (Test-Path -LiteralPath $rgCfgBak)) { [System.IO.File]::Copy($rgCfgPath, $rgCfgBak, $true) }",
                "    $nl = if ($curTxt.Contains(\"`r`n\")) { \"`r`n\" } else { \"`n\" }",
                "    $sep = if ($curTxt.Length -gt 0 -and -not $curTxt.EndsWith(\"`n\")) { $nl } else { '' }",
                "    $newTxt = $curTxt + $sep + ($addLines -join $nl) + $nl",
                "    [System.IO.File]::WriteAllText($rgCfgPath, $newTxt, (New-Object System.Text.UTF8Encoding($false)))",
                "    $rgCfgMod = $true",
                "    if (-not $rgUserEdited) { $rgPostSha = (Get-FileHash -LiteralPath $rgCfgPath -Algorithm SHA256).Hash }",
                "  }",
                "} else {",
                "  [System.IO.File]::WriteAllText($rgCfgPath, \"--max-columns=150`n--max-columns-preview`n--smart-case`n\", (New-Object System.Text.UTF8Encoding($false)))",
                "  $rgCfgMod = $true",
                "  if (-not $rgUserEdited) { $rgPostSha = (Get-FileHash -LiteralPath $rgCfgPath -Algorithm SHA256).Hash }",
                "}",
                "if ($persistUser -and $curUserRgEnv -ne $rgCfgPath) {",
                "  if (-not $rgEnvUserMod) { $origUserRgEnv = $curUserRgEnv; $rgEnvUserMod = $true }",
                "  [Environment]::SetEnvironmentVariable('RIPGREP_CONFIG_PATH', $rgCfgPath, 'User')",
                "}",
                "if ($curProcRgEnv -ne $rgCfgPath) {",
                "  if (-not $rgEnvProcMod) { $origProcRgEnv = $curProcRgEnv; $rgEnvProcMod = $true }",
                "  [Environment]::SetEnvironmentVariable('RIPGREP_CONFIG_PATH', $rgCfgPath, 'Process')",
                "}",
            ])
        step2_lines.extend([
            "if ($null -ne $prev -or $installedPkgs.Count -gt 0 -or $rgCfgMod -or $rgEnvUserMod -or $rgEnvProcMod) {",
            "  [System.IO.File]::WriteAllText($stFile, (@{installed_pkgs=@($installedPkgs); rg_cfg_mod=$rgCfgMod; rg_cfg_existed=$rgCfgExisted; rg_cfg_path=$rgCfgPath; rg_cfg_bak=$rgCfgBak; rg_post_sha256=$rgPostSha; rg_user_edited=$rgUserEdited; rg_env_user_mod=$rgEnvUserMod; rg_env_proc_mod=$rgEnvProcMod; orig_user_rg_env=$origUserRgEnv; orig_proc_rg_env=$origProcRgEnv} | ConvertTo-Json -Depth 4), (New-Object System.Text.UTF8Encoding($false)))",
            "}",
        ])
        step2_rollback = "\n".join([
            "$homeDir = if ($env:USERPROFILE) { $env:USERPROFILE } else { $HOME }",
            "$stFile = Join-Path $homeDir '.hf-state-step2_search.json'",
            "$persistUser = ($env:OS -eq 'Windows_NT' -and $env:HF_PROCESS_ENV_ONLY -ne '1')",
            "if (Test-Path -LiteralPath $stFile) {",
            "  $st = [System.IO.File]::ReadAllText($stFile, [System.Text.Encoding]::UTF8) | ConvertFrom-Json",
            "  if ($st.rg_cfg_mod -and $st.rg_cfg_path) {",
            "    $rgExistsNow = Test-Path -LiteralPath $st.rg_cfg_path",
            "    $rgModified = [bool]$st.rg_user_edited",
            "    if (-not $rgModified) {",
            "      if ($rgExistsNow) {",
            "        $curRgSha = (Get-FileHash -LiteralPath $st.rg_cfg_path -Algorithm SHA256).Hash",
            "        if (-not $st.rg_post_sha256 -or $curRgSha -ne $st.rg_post_sha256) { $rgModified = $true }",
            "      } elseif ($st.rg_cfg_existed) {",
            "        $rgModified = $true",
            "      }",
            "    }",
            "    if ($rgModified) {",
            "      Write-Warning (\"Rollback stopped: '\" + $st.rg_cfg_path + \"' was modified after apply; refusing to overwrite or delete it. Backup kept at '\" + $st.rg_cfg_bak + \"'; state kept at '\" + $stFile + \"'.\")",
            "      throw (\"ROLLBACK_ABORTED_MODIFIED_FILE: \" + $st.rg_cfg_path)",
            "    }",
            "    if ($st.rg_cfg_existed -and $st.rg_cfg_bak -and (Test-Path -LiteralPath $st.rg_cfg_bak)) {",
            "      [System.IO.File]::Copy($st.rg_cfg_bak, $st.rg_cfg_path, $true)",
            "      Remove-Item -LiteralPath $st.rg_cfg_bak -Force -ErrorAction SilentlyContinue",
            "    } elseif (-not $st.rg_cfg_existed -and $st.rg_cfg_path) {",
            "      Remove-Item -LiteralPath $st.rg_cfg_path -Force -ErrorAction SilentlyContinue",
            "    }",
            "  }",
            "  if ($st.rg_env_user_mod -and $persistUser) {",
            "    $uVal = if ($null -eq $st.orig_user_rg_env) { [NullString]::Value } else { [string]$st.orig_user_rg_env }",
            "    [Environment]::SetEnvironmentVariable('RIPGREP_CONFIG_PATH', $uVal, 'User')",
            "  }",
            "  if ($st.rg_env_proc_mod) {",
            "    if ($null -eq $st.orig_proc_rg_env) {",
            "      [Environment]::SetEnvironmentVariable('RIPGREP_CONFIG_PATH', [NullString]::Value, 'Process')",
            "      Remove-Item Env:RIPGREP_CONFIG_PATH -ErrorAction SilentlyContinue",
            "    } else {",
            "      [Environment]::SetEnvironmentVariable('RIPGREP_CONFIG_PATH', [string]$st.orig_proc_rg_env, 'Process')",
            "    }",
            "  }",
            "  foreach ($pkg in @($st.installed_pkgs)) {",
            "    if ($pkg) { winget uninstall --id $pkg --accept-source-agreements }",
            "  }",
            "  Remove-Item -LiteralPath $stFile -Force -ErrorAction SilentlyContinue",
            "}",
        ])
        codex_warn_zh = (
            " 注意：检测到 Codex——每用户 WinGet 目录（%LOCALAPPDATA%）在 Codex elevated 沙箱内不可读且可能遮蔽内置 rg，建议随后执行 `--tier admin` 镜像至 C:\\Tools\\bin。"
            if codex_detected
            else ""
        )
        codex_warn_en = (
            " Note: Codex detected — per-user WinGet rg under %LOCALAPPDATA% is unreadable inside Codex elevated sandbox and can shadow Codex's bundled rg; follow with `--tier admin` MachineToolMirror to C:\\Tools\\bin."
            if codex_detected
            else ""
        )
        items.append({
            "id": "step2_search",
            "tier": "user",
            "also_tiers": [],
            "priority": "L1",
            "requires_admin": False,
            "manual_confirmation_required": False,
            "title": pb_txt("WIN-L1-01", "title", "Install rg / fd + .ripgreprc Line Truncation"),
            "why": (
                ("用 rg/fd 替代慢速递归遍历；已有 .ripgreprc 会先备份并只追加缺的参数，重复执行保留首次原值，回滚前校验文件是否被用户改动过。" + codex_warn_zh)
                if zh
                else ("Replace slow recursive scans with rg/fd; backs up existing .ripgreprc and appends only missing options, merges state on re-apply, and checks for post-apply user edits before rollback." + codex_warn_en)
            ),
            "check_cmd": "where.exe rg; where.exe fd; [Environment]::GetEnvironmentVariable('RIPGREP_CONFIG_PATH','User')",
            "apply_cmd": "\n".join(step2_lines),
            "rollback": step2_rollback,
            "verify_cmd": diag_verify,
        })

    # 4. Step 4 (user, Zero-UAC): uv + UV_CACHE_DIR + optional target-repo <100-line AGENTS.md (manual merge/confirm for GEMINI.md/CODEBUDDY.md)
    s4 = st["step4_uv_rules"]
    if s4["checks_passed"] < s4["checks_total"]:
        step4_manual_required = False
        step4_lines = [
            "$homeDir = if ($env:USERPROFILE) { $env:USERPROFILE } else { $HOME }",
            "$stFile = Join-Path $homeDir '.hf-state-step4_uv_rules.json'",
            "$persistUser = ($env:OS -eq 'Windows_NT' -and $env:HF_PROCESS_ENV_ONLY -ne '1')",
            "$prev = if (Test-Path -LiteralPath $stFile) { [System.IO.File]::ReadAllText($stFile, [System.Text.Encoding]::UTF8) | ConvertFrom-Json } else { $null }",
            "$installedPkgs = @()",
            "if ($null -ne $prev -and $null -ne $prev.installed_pkgs) { foreach ($pk in @($prev.installed_pkgs)) { if ($pk -and -not ($installedPkgs -contains [string]$pk)) { $installedPkgs += [string]$pk } } }",
            "$uvEnvUserMod = [bool]($null -ne $prev -and $prev.uv_env_user_mod)",
            "$uvEnvProcMod = [bool]($null -ne $prev -and $prev.uv_env_proc_mod)",
            "$origUserUv = if ($uvEnvUserMod) { $prev.orig_user_uv } else { $null }",
            "$origProcUv = if ($uvEnvProcMod) { $prev.orig_proc_uv } else { $null }",
            "$agentsCreated = if ($null -ne $prev -and $prev.agents_created) { [string]$prev.agents_created } else { '' }",
            "$agentsPostSha = if ($null -ne $prev -and $prev.agents_post_sha256) { [string]$prev.agents_post_sha256 } else { '' }",
        ]
        if not s4.get("uv_found"):
            step4_lines.extend([
                "winget install --id astral-sh.uv --accept-source-agreements --accept-package-agreements",
                "if ($LASTEXITCODE -eq 0 -and -not ($installedPkgs -contains 'astral-sh.uv')) { $installedPkgs += 'astral-sh.uv' }",
            ])
        if not s4.get("uv_cache_dir_set"):
            step4_lines.extend([
                "$curUserUv = if ($persistUser) { [Environment]::GetEnvironmentVariable('UV_CACHE_DIR','User') } else { $null }",
                "$curProcUv = [Environment]::GetEnvironmentVariable('UV_CACHE_DIR','Process')",
                "$qual = try { Split-Path -Qualifier (Get-Location) -ErrorAction Stop } catch { '' }",
                "$uvCache = if ($qual) { Join-Path $qual '.uv-cache' } else { Join-Path $homeDir '.uv-cache' }",
                "if ($persistUser -and $curUserUv -ne $uvCache) {",
                "  if (-not $uvEnvUserMod) { $origUserUv = $curUserUv; $uvEnvUserMod = $true }",
                "  [Environment]::SetEnvironmentVariable('UV_CACHE_DIR', $uvCache, 'User')",
                "}",
                "if ($curProcUv -ne $uvCache) {",
                "  if (-not $uvEnvProcMod) { $origProcUv = $curProcUv; $uvEnvProcMod = $true }",
                "  [Environment]::SetEnvironmentVariable('UV_CACHE_DIR', $uvCache, 'Process')",
                "}",
            ])
        if s4.get("target_repo_checked") and target_repo is not None:
            raw_tr = str(target_repo)
            safe_tr = raw_tr.replace("'", "''")
            dup_list = s4.get("duplicate_rule_files") or (
                ["GEMINI.md", "CODEBUDDY.md"] if not s4.get("no_duplicate_rule_files") else []
            )
            dup_label = ", ".join(dup_list)
            has_dups = not s4.get("no_duplicate_rule_files")
            agents_lines = int(s4.get("agents_md_lines") or 0)
            if has_dups and agents_lines == 0:
                step4_manual_required = True
                msg = (
                    f"Manual action required: [{raw_tr}] has {dup_label} without AGENTS.md. "
                    f"Will NOT auto-move {dup_label} or generate a generic AGENTS.md template. "
                    f"Please manually merge your existing rules into a <100-line AGENTS.md before removing {dup_label}."
                    if not zh
                    else (
                        f"需人工确认：[{raw_tr}] 仅有 {dup_label} 而无 AGENTS.md。"
                        f"不会自动移走 {dup_label}，也不会生成通用模板；请手动将其中的规则合并至 <100 行 AGENTS.md，确认无遗漏后再移除旧文件。"
                    )
                )
                step4_lines.append("Write-Warning '" + msg.replace("'", "''") + "'")
            elif has_dups and agents_lines > 0:
                step4_manual_required = True
                if not s4.get("agents_md_concise"):
                    trim_msg = (
                        f"Manual action required: existing AGENTS.md in [{raw_tr}] has >=100 lines; trim it manually using docs/AGENT_RULES_AND_CONSTRAINTS.md."
                        if not zh
                        else f"需人工确认：[{raw_tr}] 的现有 AGENTS.md 超过 100 行，请参照 docs/AGENT_RULES_AND_CONSTRAINTS.md 手动精简。"
                    )
                    step4_lines.append("Write-Warning '" + trim_msg.replace("'", "''") + "'")
                msg = (
                    f"Manual confirmation required: [{raw_tr}] has both AGENTS.md and {dup_label}. "
                    f"Contents may differ, so will NOT auto-move {dup_label}. "
                    f"Diff them first and confirm all needed rules are in AGENTS.md before moving or removing {dup_label}."
                    if not zh
                    else (
                        f"需人工确认：[{raw_tr}] 同时存在 AGENTS.md 与 {dup_label}，内容可能不同，不会自动移走。"
                        f"请先比对差异并确认已合入 AGENTS.md，经确认后再手动移走或删除 {dup_label}。"
                    )
                )
                step4_lines.append("Write-Warning '" + msg.replace("'", "''") + "'")
            elif not s4.get("agents_md_concise"):
                if agents_lines == 0:
                    step4_lines.extend([
                        f"$agentsFile = Join-Path '{safe_tr}' 'AGENTS.md'",
                        "if (-not (Test-Path -LiteralPath $agentsFile)) {",
                        "  [System.IO.File]::WriteAllText($agentsFile, \"# AGENTS.md`n`n1. Verify against actual source code and command output.`n2. Prefer rg/fd over recursive directory scans.`n3. Run targeted tests first and report exact results.`n\", (New-Object System.Text.UTF8Encoding($false)))",
                        "  if (-not $agentsCreated) {",
                        "    $agentsCreated = $agentsFile",
                        "    $agentsPostSha = (Get-FileHash -LiteralPath $agentsFile -Algorithm SHA256).Hash",
                        "  }",
                        "}",
                    ])
                else:
                    step4_manual_required = True
                    trim_msg = (
                        f"Manual action required: existing AGENTS.md in [{raw_tr}] has >=100 lines; trim it manually using docs/AGENT_RULES_AND_CONSTRAINTS.md."
                        if not zh
                        else f"需人工确认：[{raw_tr}] 的现有 AGENTS.md 超过 100 行，请参照 docs/AGENT_RULES_AND_CONSTRAINTS.md 手动精简。"
                    )
                    step4_lines.append("Write-Warning '" + trim_msg.replace("'", "''") + "'")
        step4_lines.extend([
            "if ($null -ne $prev -or $installedPkgs.Count -gt 0 -or $uvEnvUserMod -or $uvEnvProcMod -or $agentsCreated) {",
            "  [System.IO.File]::WriteAllText($stFile, (@{installed_pkgs=@($installedPkgs); uv_env_user_mod=$uvEnvUserMod; uv_env_proc_mod=$uvEnvProcMod; orig_user_uv=$origUserUv; orig_proc_uv=$origProcUv; agents_created=$agentsCreated; agents_post_sha256=$agentsPostSha} | ConvertTo-Json -Depth 4), (New-Object System.Text.UTF8Encoding($false)))",
            "}",
        ])
        step4_rollback = "\n".join([
            "$homeDir = if ($env:USERPROFILE) { $env:USERPROFILE } else { $HOME }",
            "$stFile = Join-Path $homeDir '.hf-state-step4_uv_rules.json'",
            "$persistUser = ($env:OS -eq 'Windows_NT' -and $env:HF_PROCESS_ENV_ONLY -ne '1')",
            "if (Test-Path -LiteralPath $stFile) {",
            "  $st = [System.IO.File]::ReadAllText($stFile, [System.Text.Encoding]::UTF8) | ConvertFrom-Json",
            "  if ($st.agents_created -and (Test-Path -LiteralPath $st.agents_created)) {",
            "    $curAgentsSha = (Get-FileHash -LiteralPath $st.agents_created -Algorithm SHA256).Hash",
            "    if (-not $st.agents_post_sha256 -or $curAgentsSha -ne $st.agents_post_sha256) {",
            "      Write-Warning (\"Rollback stopped: '\" + $st.agents_created + \"' was modified after apply; refusing to delete or overwrite it. State kept at '\" + $stFile + \"'.\")",
            "      throw (\"ROLLBACK_ABORTED_MODIFIED_FILE: \" + $st.agents_created)",
            "    }",
            "  }",
            "  if ($st.uv_env_user_mod -and $persistUser) {",
            "    $uVal = if ($null -eq $st.orig_user_uv) { [NullString]::Value } else { [string]$st.orig_user_uv }",
            "    [Environment]::SetEnvironmentVariable('UV_CACHE_DIR', $uVal, 'User')",
            "  }",
            "  if ($st.uv_env_proc_mod) {",
            "    if ($null -eq $st.orig_proc_uv) {",
            "      [Environment]::SetEnvironmentVariable('UV_CACHE_DIR', [NullString]::Value, 'Process')",
            "      Remove-Item Env:UV_CACHE_DIR -ErrorAction SilentlyContinue",
            "    } else {",
            "      [Environment]::SetEnvironmentVariable('UV_CACHE_DIR', [string]$st.orig_proc_uv, 'Process')",
            "    }",
            "  }",
            "  if ($st.agents_created -and (Test-Path -LiteralPath $st.agents_created)) { Remove-Item -LiteralPath $st.agents_created -Force -ErrorAction SilentlyContinue }",
            "  foreach ($pkg in @($st.installed_pkgs)) {",
            "    if ($pkg) { winget uninstall --id $pkg --accept-source-agreements }",
            "  }",
            "  Remove-Item -LiteralPath $stFile -Force -ErrorAction SilentlyContinue",
            "}",
        ])
        items.append({
            "id": "step4_uv_rules",
            "tier": "user",
            "also_tiers": [],
            "priority": "L1",
            "requires_admin": False,
            "manual_confirmation_required": step4_manual_required,
            "title": "uv 同卷缓存与目标仓库精简 AGENTS.md" if zh else "Same-Volume UV_CACHE_DIR & Target-Repo Concise AGENTS.md",
            "why": (
                "同卷硬链接提速 1.52× 零跨卷告警；传 --target-repo 检查目标仓库规则文件——若已存在 GEMINI.md/CODEBUDDY.md 不会自动移走也不生成通用模板，仅提示人工合并/确认并允许保留为待办。"
                if zh
                else "Same-volume hardlinks 1.52x faster with 0 cross-volume warnings; --target-repo never auto-moves GEMINI.md/CODEBUDDY.md or generates a generic AGENTS.md over them (prompts for manual merge/confirmation and may remain pending)."
            ),
            "check_cmd": "uv --version; [Environment]::GetEnvironmentVariable('UV_CACHE_DIR','User')",
            "apply_cmd": "\n".join(step4_lines),
            "rollback": step4_rollback,
            "verify_cmd": diag_verify,
        })

    # 5. User-scope reconciler self-heal drifts (WorkBuddy skillOverrides, .wslconfig)
    user_drifts = [d for d in plan_report.get("drifts", []) if d.get("scope") == "user"]
    if user_drifts:
        drift_ids = ", ".join(f"{d['domain']}.{d['id']}" for d in user_drifts)
        rec_apply = "\n".join([
            "$homeDir = if ($env:USERPROFILE) { $env:USERPROFILE } else { $HOME }",
            "$stFile = Join-Path $homeDir '.hf-state-reconcile_user_drifts.json'",
            "$prev = if (Test-Path -LiteralPath $stFile) { [System.IO.File]::ReadAllText($stFile, [System.Text.Encoding]::UTF8) | ConvertFrom-Json } else { $null }",
            "$bakDir = if ($null -ne $prev -and $prev.bak_dir) { [string]$prev.bak_dir } else { Join-Path $homeDir '.hf-reconcile-bak' }",
            "$getSha = { param($p) if (Test-Path -LiteralPath $p) { (Get-FileHash -Algorithm SHA256 -LiteralPath $p).Hash } else { $null } }",
            "$trackedMap = @{}",
            "if ($null -ne $prev -and $null -ne $prev.tracked) {",
            "  foreach ($t in @($prev.tracked)) {",
            "    if ($null -ne $t -and $t.path) {",
            "      $psha = if ($null -ne $t.post_sha256) { [string]$t.post_sha256 } else { $null }",
            "      $trackedMap[[string]$t.path] = @{path=[string]$t.path; existed=[bool]$t.existed; bak=[string]$t.bak; post_existed=[bool]$t.post_existed; post_sha256=$psha; user_edited=[bool]$t.user_edited}",
            "    }",
            "  }",
            "}",
            "foreach ($rel in @('.wslconfig', (Join-Path '.workbuddy' 'settings.json'))) {",
            "  $fp = Join-Path $homeDir $rel",
            "  if (-not $trackedMap.ContainsKey($fp)) {",
            "    $ex = Test-Path -LiteralPath $fp",
            "    $bak = $fp + '.hf-bak'",
            "    if ($ex -and -not (Test-Path -LiteralPath $bak)) { [System.IO.File]::Copy($fp, $bak, $true) }",
            "    $trackedMap[$fp] = @{path=$fp; existed=$ex; bak=$bak; post_existed=$false; post_sha256=$null; user_edited=$false}",
            "  } else {",
            "    $curEx = Test-Path -LiteralPath $fp",
            "    $curSha = & $getSha $fp",
            "    if ($trackedMap[$fp].post_existed) {",
            "      if (-not $curEx -or $curSha -ne $trackedMap[$fp].post_sha256) { $trackedMap[$fp].user_edited = $true }",
            "    } elseif ($curEx) {",
            "      $trackedMap[$fp].user_edited = $true",
            "    }",
            "  }",
            "}",
            "[System.IO.File]::WriteAllText($stFile, (@{tracked=@($trackedMap.Values); bak_dir=$bakDir} | ConvertTo-Json -Depth 5), (New-Object System.Text.UTF8Encoding($false)))",
            "python -B -X utf8 scripts/reconcile.py --mode apply-user --approve --backup-dir $bakDir",
            "foreach ($k in @($trackedMap.Keys)) {",
            "  $trackedMap[$k].post_existed = (Test-Path -LiteralPath $k)",
            "  $trackedMap[$k].post_sha256 = & $getSha $k",
            "}",
            "[System.IO.File]::WriteAllText($stFile, (@{tracked=@($trackedMap.Values); bak_dir=$bakDir} | ConvertTo-Json -Depth 5), (New-Object System.Text.UTF8Encoding($false)))",
        ])
        rec_rollback = "\n".join([
            "$homeDir = if ($env:USERPROFILE) { $env:USERPROFILE } else { $HOME }",
            "$stFile = Join-Path $homeDir '.hf-state-reconcile_user_drifts.json'",
            "$getSha = { param($p) if (Test-Path -LiteralPath $p) { (Get-FileHash -Algorithm SHA256 -LiteralPath $p).Hash } else { $null } }",
            "if (Test-Path -LiteralPath $stFile) {",
            "  $st = [System.IO.File]::ReadAllText($stFile, [System.Text.Encoding]::UTF8) | ConvertFrom-Json",
            "  $remaining = @()",
            "  $modifiedFiles = @()",
            "  foreach ($t in @($st.tracked)) {",
            "    if ($null -eq $t -or -not $t.path) { continue }",
            "    $curEx = Test-Path -LiteralPath $t.path",
            "    $curSha = & $getSha $t.path",
            "    $isMod = [bool]$t.user_edited",
            "    if (-not $isMod) {",
            "      if ($t.post_existed) {",
            "        if (-not $curEx -or $curSha -ne [string]$t.post_sha256) { $isMod = $true }",
            "      } elseif ($curEx) {",
            "        $isMod = $true",
            "      }",
            "    }",
            "    if ($isMod) {",
            "      $remaining += $t",
            "      $modifiedFiles += [string]$t.path",
            "      Write-Warning ('ROLLBACK_SKIPPED_MODIFIED_FILE: ' + $t.path + ' was modified after apply; leaving file and backup untouched.')",
            "    } else {",
            "      if ($t.existed -and $t.bak -and (Test-Path -LiteralPath $t.bak)) {",
            "        [System.IO.File]::Copy($t.bak, $t.path, $true)",
            "        Remove-Item -LiteralPath $t.bak -Force -ErrorAction SilentlyContinue",
            "      } elseif (-not $t.existed) {",
            "        if ($curEx) { Remove-Item -LiteralPath $t.path -Force -ErrorAction SilentlyContinue }",
            "        if ($t.bak -and (Test-Path -LiteralPath $t.bak)) { Remove-Item -LiteralPath $t.bak -Force -ErrorAction SilentlyContinue }",
            "      }",
            "    }",
            "  }",
            "  if ($modifiedFiles.Count -gt 0) {",
            "    [System.IO.File]::WriteAllText($stFile, (@{tracked=@($remaining); bak_dir=$st.bak_dir} | ConvertTo-Json -Depth 5), (New-Object System.Text.UTF8Encoding($false)))",
            "    throw ('ROLLBACK_ABORTED_MODIFIED_FILE: Refused to overwrite/delete modified file(s): ' + ($modifiedFiles -join ', '))",
            "  }",
            "  if ($st.bak_dir -and (Test-Path -LiteralPath $st.bak_dir)) {",
            "    Get-ChildItem -LiteralPath $st.bak_dir -Force -File -ErrorAction SilentlyContinue | Remove-Item -Force -ErrorAction SilentlyContinue",
            "    Remove-Item -LiteralPath $st.bak_dir -Force -ErrorAction SilentlyContinue",
            "  }",
            "  Remove-Item -LiteralPath $stFile -Force -ErrorAction SilentlyContinue",
            "}",
        ])
        items.append({
            "id": "reconcile_user_drifts",
            "tier": "user",
            "also_tiers": ["harnesses"],
            "priority": "L1",
            "requires_admin": False,
            "manual_confirmation_required": False,
            "title": (f"用户态声明式自愈（{drift_ids}）" if zh else f"User-Scope Declarative Self-Heal ({drift_ids})"),
            "why": "自动备份并修复用户级配置漂移（如 WorkBuddy 隐藏 Skill 覆写、.wslconfig 分节键），全程免 UAC，支持一键精确回滚。" if zh else "Automatically backs up and heals user-level drifts (WorkBuddy skillOverrides, .wslconfig sections) with zero UAC and exact rollback.",
            "check_cmd": "python -B -X utf8 scripts/reconcile.py --mode apply-user",
            "apply_cmd": rec_apply,
            "rollback": rec_rollback,
            "verify_cmd": "python -B -X utf8 scripts/reconcile.py --mode plan",
        })

    # 6. Admin-scope sandbox & ACL hardening (C:\Tools\bin mirror + /inheritance:r + ripgreprc)
    admin_drifts = [d for d in plan_report.get("drifts", []) if d.get("scope") in ("admin", "machine")]
    if admin_drifts:
        drift_ids = ", ".join(f"{d['domain']}.{d['id']}" for d in admin_drifts[:5])
        items.append({
            "id": "admin_sandbox_acl_hardening",
            "tier": "admin",
            "also_tiers": [],
            "priority": "L2",
            "requires_admin": True,
            "manual_confirmation_required": True,
            "title": (f"系统级工具链镜像与 NTFS 断继承 ACL 加固（按需可选 · {drift_ids}）" if zh else f"Machine Tool Mirror & Non-Inheriting NTFS ACL Hardening (Opt-In · {drift_ids})"),
            "why": "【仅在 Codex 沙箱读不到工具时按需启用，非默认步骤】将 WinGet 工具镜像至 C:\\Tools\\bin 供沙箱读取，并用 /inheritance:r 剥离继承的 Authenticated Users 写权。" if zh else "[Opt-in only when Codex sandbox cannot read tools — NOT a default step] Mirrors WinGet rg/fd/uv/jq to C:\\Tools\\bin for sandbox read access while stripping inherited Authenticated Users write ACEs.",
            "check_cmd": "powershell.exe -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File .agents/skills/windows-agent-toolchain-remediation/scripts/apply.ps1 -Action MachineToolMirror -AddToolsDirToMachinePath",
            "apply_cmd": "# After reviewing dry-run above, run in elevated PowerShell with -Approve (backs up ACL & generates rollback-*.ps1 first):\npowershell.exe -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File .agents/skills/windows-agent-toolchain-remediation/scripts/apply.ps1 -Action MachineToolMirror -AddToolsDirToMachinePath -Approve",
            "rollback": "执行脚本自动生成的 rollback-MachineToolMirror-*.ps1（含 icacls /restore 与 PATH 还原）。" if zh else "Run the auto-generated rollback-MachineToolMirror-*.ps1 (restores ACLs & PATH).",
            "verify_cmd": "python -B -X utf8 scripts/hf.py verify --backend local --strict",
        })

    # 7. Step 5 (wsl2): Only when WSL is installed and has gaps
    s5 = st["step5_wsl2"]
    if s5.get("installed") and (not s5.get("probed") or s5["checks_passed"] < s5["checks_total"]):
        items.append({
            "id": "step5_wsl2",
            "tier": "wsl2",
            "also_tiers": [],
            "priority": "L3",
            "requires_admin": False,
            "manual_confirmation_required": True,
            "title": pb_txt("WSL-P0-01", "title", "WSL2 ext4 Boundary & PATH Cleanup"),
            "why": pb_txt("WSL-P0-01", "why", "ext4 is 42x-106x faster than /mnt 9P; disabling appendWindowsPath speeds PATH 37.2x."),
            "check_cmd": "wsl.exe -l --running -q",
            "apply_cmd": "# Read .agents/skills/wsl2-agent-preflight/SKILL.md and apply inside your chosen running distro only",
            "rollback": pb_txt("WSL-P0-01", "rollback", "Restore /etc/wsl.conf backup and run wsl --terminate <Distro>."),
            "verify_cmd": f"python -B -X utf8 scripts/hf.py verify --backend local --lang {lang}",
        })

    # 8. Step 6 (harnesses): Only detected harnesses that are not ready
    s6 = st["step6_harnesses"]
    needs_h = [h for h in s6.get("detected", []) if h.get("status") == "needs_fix"]
    for h in needs_h:
        hid = h["id"]
        doc_map = {
            "dsh": "docs/harnesses/deepseek-harness.md",
            "codex": "docs/harnesses/codex.md",
            "antigravity": "docs/harnesses/antigravity.md",
            "workbuddy": "docs/harnesses/workbuddy.md",
            "opencode": "docs/harnesses/opencode.md",
        }
        is_p0_h = hid == "dsh"
        h_manual = hid != "dsh"
        if hid == "dsh":
            h_apply = "\n".join([
                "$homeDir = if ($env:USERPROFILE) { $env:USERPROFILE } else { $HOME }",
                "$stFile = Join-Path $homeDir '.hf-state-harness_dsh.json'",
                "$persistUser = ($env:OS -eq 'Windows_NT' -and $env:HF_PROCESS_ENV_ONLY -ne '1')",
                "$prev = if (Test-Path -LiteralPath $stFile) { [System.IO.File]::ReadAllText($stFile, [System.Text.Encoding]::UTF8) | ConvertFrom-Json } else { $null }",
                "$userChanged = [bool]($null -ne $prev -and $prev.user_changed)",
                "$origUser = if ($userChanged) { $prev.orig_user } else { $null }",
                "$procChanged = [bool]($null -ne $prev -and $prev.proc_changed)",
                "$origProc = if ($procChanged) { $prev.orig_proc } else { $null }",
                "$ou = if ($persistUser) { [Environment]::GetEnvironmentVariable('DSH_PERMISSION_MODE','User') } else { $null }",
                "$op = [Environment]::GetEnvironmentVariable('DSH_PERMISSION_MODE','Process')",
                "if ($persistUser -and $ou -ne 'workspace-write') {",
                "  if (-not $userChanged) { $origUser = $ou; $userChanged = $true }",
                "  [Environment]::SetEnvironmentVariable('DSH_PERMISSION_MODE','workspace-write','User')",
                "}",
                "if ($op -ne 'workspace-write') {",
                "  if (-not $procChanged) { $origProc = $op; $procChanged = $true }",
                "  [Environment]::SetEnvironmentVariable('DSH_PERMISSION_MODE','workspace-write','Process')",
                "}",
                "if ($null -ne $prev -or $userChanged -or $procChanged) {",
                "  [System.IO.File]::WriteAllText($stFile, (@{user_changed=$userChanged; orig_user=$origUser; proc_changed=$procChanged; orig_proc=$origProc} | ConvertTo-Json -Depth 4), (New-Object System.Text.UTF8Encoding($false)))",
                "}",
            ])
            h_rollback = "\n".join([
                "$homeDir = if ($env:USERPROFILE) { $env:USERPROFILE } else { $HOME }",
                "$stFile = Join-Path $homeDir '.hf-state-harness_dsh.json'",
                "$persistUser = ($env:OS -eq 'Windows_NT' -and $env:HF_PROCESS_ENV_ONLY -ne '1')",
                "if (Test-Path -LiteralPath $stFile) {",
                "  $st = [System.IO.File]::ReadAllText($stFile, [System.Text.Encoding]::UTF8) | ConvertFrom-Json",
                "  if ($st.user_changed -and $persistUser) {",
                "    $uVal = if ($null -eq $st.orig_user) { [NullString]::Value } else { [string]$st.orig_user }",
                "    [Environment]::SetEnvironmentVariable('DSH_PERMISSION_MODE', $uVal, 'User')",
                "  }",
                "  if ($st.proc_changed) {",
                "    if ($null -eq $st.orig_proc) {",
                "      [Environment]::SetEnvironmentVariable('DSH_PERMISSION_MODE', [NullString]::Value, 'Process')",
                "      Remove-Item Env:DSH_PERMISSION_MODE -ErrorAction SilentlyContinue",
                "    } else {",
                "      [Environment]::SetEnvironmentVariable('DSH_PERMISSION_MODE', [string]$st.orig_proc, 'Process')",
                "    }",
                "  }",
                "  Remove-Item -LiteralPath $stFile -Force -ErrorAction SilentlyContinue",
                "}",
            ])
        else:
            h_apply = f"# Follow {doc_map.get(hid, 'docs/harnesses/README.md')} (backup first)"
            h_rollback = "# Revert added user env/config or restore .bak backup per guide."
        items.append({
            "id": f"harness_{hid}",
            "tier": "p0" if is_p0_h else "harnesses",
            "also_tiers": ["harnesses", "user"],
            "priority": "P0" if is_p0_h else "L1",
            "requires_admin": False,
            "manual_confirmation_required": h_manual,
            "title": (f"{h['name']} 专项配置修复" if zh else f"{h['name']} Targeted Configuration Fix"),
            "why": (f"检测到本机已安装 {h['name']} 但关键安全/提速项未就绪，详见 {doc_map.get(hid, 'docs/harnesses/README.md')}。" if zh else f"Detected {h['name']} with pending safety/speed items; see {doc_map.get(hid, 'docs/harnesses/README.md')}."),
            "check_cmd": "python -B -X utf8 scripts/reconcile.py --mode plan",
            "apply_cmd": h_apply,
            "rollback": h_rollback,
            "verify_cmd": diag_verify,
        })

    if tier == "all":
        return items
    return [it for it in items if it["tier"] == tier or tier in it.get("also_tiers", [])]


def cmd_diagnose(args: argparse.Namespace) -> int:
    lang = args.lang
    T = UI[lang]
    spec = json.loads(args.spec.read_text(encoding="utf-8"))
    ed_info = get_windows_edition_info()
    target_repo = args.target_repo.resolve() if args.target_repo is not None else None
    snap = audit.collect_snapshot(
        REPO_ROOT,
        wsl_distro=args.wsl_distro,
        allow_wsl_wakeup=args.allow_wsl_wakeup,
        target_repo=target_repo,
    )
    plan_rep = reconcile.evaluate_plan(spec)
    planned = build_progressive_plan(snap, plan_rep, tier="all", lang=lang, target_repo=target_repo)

    payload = {
        "schema": "harness-foundry-diagnose/v2.6",
        "captured_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "environment": ed_info,
        "audit_snapshot": snap,
        "reconcile_plan": {
            "drift_count": plan_rep["drift_count"],
            "host_defect_count": plan_rep["host_defect_count"],
            "layout_not_adopted_count": plan_rep["layout_not_adopted_count"],
            "drifts": plan_rep["drifts"],
        },
        "verify_backend": "local",
        "pending_action_count": len(planned),
        "pending_tiers": sorted({p["tier"] for p in planned}),
    }

    if args.out is not None:
        out_p = Path(args.out).resolve()
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    if args.as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0

    zh = lang == "zh"
    st = snap["steps"]
    h_names = [h["name"] for h in st["step6_harnesses"]["detected"]]
    ed_str = f"{ed_info['os']} ({ed_info['edition_id']} {ed_info['display_version']} {ed_info['build_ubr']})".strip() if ed_info["edition_id"] else ed_info["os"]
    ram_str = f"{ed_info['total_ram_gb']} GB" if ed_info["total_ram_gb"] is not None else "unknown"

    print(f"## {T['diag_title']}\n")
    print(f"- **{T['os_lbl']}**: `{ed_str}`")
    print(f"- **{T['ram_lbl']}**: `{ram_str}`")
    print(f"- **{T['harnesses_lbl']}**: {', '.join(h_names) if h_names else T['none']}")
    print(
        f"- **Reconciler**: `host_defects={plan_rep['host_defect_count']}` · "
        f"`layout_not_adopted={plan_rep['layout_not_adopted_count']}` · `pending_actions={len(planned)}`\n"
    )

    print(f"| {T['tier_col']} | {T['step_col']} | {T['uac_col']} | {T['status_col']} | {T['detail_col']} |")
    print("|---|---|---|---|---|")
    row_meta = [
        ("P0", "step1_shell", T["uac_yes"]),
        ("L1 (user)", "step2_search", T["uac_no"]),
        ("L1 (user)", "step3_encoding_git", T["uac_no"]),
        ("L1 (user)", "step4_uv_rules", T["uac_no"]),
        ("L3 (wsl2)", "step5_wsl2", T["uac_wsl"]),
        ("L1 (harnesses)", "step6_harnesses", T["uac_no"]),
    ]
    for tier_lbl, sid, uac_lbl in row_meta:
        d = st[sid]
        if sid == "step5_wsl2" and not d.get("installed"):
            status, detail = T["skip"], "—"
        elif sid == "step5_wsl2" and not d.get("probed"):
            n_dist = d.get("distros", 0)
            status, detail = T["idle"], (f"{n_dist} 个发行版" if zh else f"{n_dist} distros")
        elif sid == "step1_shell" and d.get("blocker"):
            status, detail = T["block"], f"{d['pwsh_install_type']} {d['version']}"
        elif d["checks_total"] == 0:
            status, detail = T["skip"], "0/0"
        elif d["checks_passed"] >= d["checks_total"]:
            status, detail = T["ok"], f"{d['checks_passed']}/{d['checks_total']}"
        else:
            status, detail = T["need"], f"{d['checks_passed']}/{d['checks_total']}"
        print(f"| **{tier_lbl}** | `{sid}` | {uac_lbl} | {status} | {detail} |")

    print(f"\n> {T['next_diag']}")
    return 0


def cmd_plan(args: argparse.Namespace) -> int:
    lang = args.lang
    T = UI[lang]
    spec = json.loads(args.spec.read_text(encoding="utf-8"))
    target_repo = args.target_repo.resolve() if args.target_repo is not None else None
    snap = audit.collect_snapshot(
        REPO_ROOT,
        wsl_distro=args.wsl_distro,
        allow_wsl_wakeup=args.allow_wsl_wakeup,
        target_repo=target_repo,
    )
    plan_rep = reconcile.evaluate_plan(spec)
    items = build_progressive_plan(snap, plan_rep, tier=args.tier, lang=lang, target_repo=target_repo)

    manual_cnt = sum(1 for it in items if it.get("manual_confirmation_required"))
    payload = {
        "schema": "harness-foundry-plan/v2.4",
        "tier": args.tier,
        "item_count": len(items),
        "auto_item_count": len(items) - manual_cnt,
        "manual_item_count": manual_cnt,
        "items": items,
    }
    if args.as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0

    print(f"## {T['plan_title']} (`--tier {args.tier}`)\n")
    if not items:
        print(f"- {T['no_items']}")
        return 0

    for idx, it in enumerate(items, 1):
        priv = T["uac_yes"] if it["requires_admin"] else T["uac_no"]
        man_tag = (" · 需人工确认" if lang == "zh" else " · Manual Confirmation") if it.get("manual_confirmation_required") else ""
        print(f"### {idx}. [{it['priority']} / {priv}{man_tag}] {it['title']} (`{it['id']}`)")
        print(f"- **Why**: {it['why']}")
        print(f"- **{T['check_lbl']}**: `{it['check_cmd']}`")
        print(f"- **{T['apply_lbl']}**:\n```powershell\n{it['apply_cmd']}\n```")
        if "\n" in str(it["rollback"]):
            print(f"- **{T['rollback_lbl']}**:\n```powershell\n{it['rollback']}\n```")
        else:
            print(f"- **{T['rollback_lbl']}**: {it['rollback']}")
        print(f"- **{T['verify_lbl']}**: `{it['verify_cmd']}`\n")

    print(f"> {T['next_plan']}")
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    lang = args.lang
    zh = lang == "zh"
    T = UI[lang]
    requested_backend = str(args.backend).strip().lower()

    if requested_backend == "hyperv-vm":
        msg = (
            "错误：后端 'hyperv-vm' 已在批次 B1 移出 scripts/hf.py，迁至独立脚本 extras/hyperv-home/enable_hyperv_home.py"
            "（详见 extras/hyperv-home/README.md 与 docs/decisions/ADR-011-batch-b1-repository-pruning-and-extras-split.md）。"
            "scripts/hf.py verify 仅保留本地验证（--backend local）。"
            if zh
            else "Error: backend 'hyperv-vm' was moved out of scripts/hf.py to standalone extras/hyperv-home/enable_hyperv_home.py "
            "(see extras/hyperv-home/README.md and docs/decisions/ADR-011-batch-b1-repository-pruning-and-extras-split.md). "
            "scripts/hf.py verify now supports local verification only (--backend local)."
        )
        print(msg, file=sys.stderr)
        return 2

    if requested_backend in ("windows-sandbox", "wsl2-clone"):
        msg = (
            f"错误：只输出文本/配置的后端 '{requested_backend}' 已在批次 B1 删除"
            "（详见 docs/decisions/ADR-011-batch-b1-repository-pruning-and-extras-split.md）。"
            "scripts/hf.py verify 仅保留本地验证（--backend local）；如需 Windows 家庭版 Hyper-V 脚本请见 extras/hyperv-home/。"
            if zh
            else f"Error: text-only backend '{requested_backend}' was removed in Batch B1 "
            "(see docs/decisions/ADR-011-batch-b1-repository-pruning-and-extras-split.md). "
            "scripts/hf.py verify now supports local verification only (--backend local); "
            "for Windows Home Hyper-V setup, see extras/hyperv-home/."
        )
        print(msg, file=sys.stderr)
        return 2

    if requested_backend not in ("local", "auto"):
        msg = (
            f"错误：未知后端 '{args.backend}'。scripts/hf.py verify 仅支持 '--backend local'（另见 extras/hyperv-home/）。"
            if zh
            else f"Error: unknown backend '{args.backend}'. scripts/hf.py verify supports '--backend local' only (see also extras/hyperv-home/)."
        )
        print(msg, file=sys.stderr)
        return 2

    spec = json.loads(args.spec.read_text(encoding="utf-8"))
    vrep = reconcile.run_verify(spec)
    v = vrep["verify"]
    out_payload: dict[str, Any] = {
        "schema": "harness-foundry-verify/v2.6",
        "backend": "local",
        "requested_backend": requested_backend,
        "execution_kind": "live_local_verify",
        "local_verify": {
            "drift_count": vrep["drift_count"],
            "host_defect_count": vrep["host_defect_count"],
            "layout_not_adopted_count": vrep["layout_not_adopted_count"],
            "all_write_refusals_passed": v["all_write_refusals_passed"],
            "all_tools_rc0": v["all_tools_rc0"],
            "user_uv_cache_status": v["user_uv_cache_status"],
            "process_appcontainer": v.get("process_appcontainer"),
        },
    }
    exit_code = 0
    if args.strict and (
        vrep["drift_count"] > 0
        or v["all_write_refusals_passed"] is not True
        or not v["all_tools_rc0"]
        or v["user_uv_cache_status"] in ("unwritable", "non_owner_write_leak")
    ):
        exit_code = 2

    if args.as_json:
        print(json.dumps(out_payload, indent=2, ensure_ascii=False))
        return exit_code

    print(f"## {T['verify_title']} (`--backend local`)\n")
    print(
        f"- `drift_count={vrep['drift_count']}` (`host_defects={vrep['host_defect_count']}`, "
        f"`layout_not_adopted={vrep['layout_not_adopted_count']}`)"
    )
    print(f"- `write_refusals_all_pass={v['all_write_refusals_passed']}` · `all_tools_rc0={v['all_tools_rc0']}` · `uv_cache={v['user_uv_cache_status']}`")
    for wr in v["negative_write_refusal"]:
        print(f"  - `{wr['id']}`: refused=`{wr['refused']}` write_dac_refused=`{wr['write_dac_refused']}` ({wr['reason']})")
    return exit_code


def main() -> int:
    ap = argparse.ArgumentParser(
        prog="hf.py",
        description="Harness Foundry v2.6 — Unified 3-Stage CLI: Diagnose -> Plan -> Verify",
    )
    sub = ap.add_subparsers(dest="command", required=True)

    p_diag = sub.add_parser("diagnose", help="Strictly zero-write host & 7-Harness diagnosis")
    p_diag.add_argument("--spec", type=Path, default=reconcile.DEFAULT_SPEC)
    p_diag.add_argument("--lang", choices=["zh", "en"], default="zh")
    p_diag.add_argument("--json", action="store_true", dest="as_json")
    p_diag.add_argument("--out", type=Path, default=None, help="Optional path to save sanitized diagnose JSON")
    p_diag.add_argument("--target-repo", type=Path, default=None, help="Optional path to your project repo to check AGENTS.md")
    p_diag.add_argument("--wsl-distro", default="")
    p_diag.add_argument("--allow-wsl-wakeup", action="store_true")

    p_plan = sub.add_parser("plan", help="Strictly zero-write progressive plan with exact commands & rollbacks")
    p_plan.add_argument("--spec", type=Path, default=reconcile.DEFAULT_SPEC)
    p_plan.add_argument("--tier", choices=["all", "p0", "user", "admin", "wsl2", "harnesses"], default="all")
    p_plan.add_argument("--lang", choices=["zh", "en"], default="zh")
    p_plan.add_argument("--json", action="store_true", dest="as_json")
    p_plan.add_argument("--target-repo", type=Path, default=None, help="Optional path to your project repo to check AGENTS.md")
    p_plan.add_argument("--wsl-distro", default="")
    p_plan.add_argument("--allow-wsl-wakeup", action="store_true")

    p_ver = sub.add_parser("verify", help="Verify local state non-destructively (--backend local)")
    p_ver.add_argument("--spec", type=Path, default=reconcile.DEFAULT_SPEC)
    p_ver.add_argument("--backend", default="local", help="Verification backend (local only; removed backends return a clear migration error)")
    p_ver.add_argument("--strict", action="store_true", help="Exit 2 if local verify detects drifts or failures")
    p_ver.add_argument("--lang", choices=["zh", "en"], default="zh")
    p_ver.add_argument("--json", action="store_true", dest="as_json")

    args = ap.parse_args()
    if args.command == "diagnose":
        return cmd_diagnose(args)
    if args.command == "plan":
        return cmd_plan(args)
    return cmd_verify(args)


if __name__ == "__main__":
    raise SystemExit(main())
