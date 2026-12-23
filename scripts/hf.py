#!/usr/bin/env python3
"""Unified CLI for EarthSeek/harness-foundry (v2.7).

Primary 3-verb product surface (with full backward-compatible aliases):
  1. check     — Strictly zero-write host & 7-Harness probe (`--live` runs local non-mutating verify)
                 Aliases: `diagnose` (= `check`), `verify` (= `check --live`)
  2. fix       — List pending items (<3 KB, no scripts), preview one item (`fix <id>`, `--show` for script),
                 or apply ONE approved zero-UAC automated item (`fix <id> --apply`) + fresh re-check
                 Alias: `plan` (full progressive plan with scripts & rollbacks)
  3. undo      — Discover `~/.hf-state-*.json` rollbackable items, preview (`undo <id>`), or roll back
                 (`undo <id> --apply`) independently of `plan` and `--target-repo`

Exit codes (`fix --apply` / `undo --apply`):
  0 — Completed cleanly (and post-apply re-check confirms item resolved)
  1 — Execution failed (PowerShell / external command like winget non-zero, or rollback guard stopped)
  2 — Applied cleanly, but post-apply re-check still reports this item pending (e.g. reopen terminal for PATH)
  3 — Refused (missing <id> with --apply, admin/manual confirmation required, unknown <id>, or no state to undo)

Safety invariants:
  - Strictly ZERO disk writes unless `--out` (check/diagnose) or `--apply` (fix/undo) is explicitly passed.
  - Zero WSL cold-starts, zero credential/PII output, zero model/sandbox/Defender downgrades.
  - Pure Python 3.10+ stdlib; thin façade reusing `audit.py`, `reconcile.py`, and `hf_common.py`.
"""

from __future__ import annotations

import sys

# Must be set BEFORE importing any stdlib or sibling modules so read-only commands write ZERO .pyc files
sys.dont_write_bytecode = True

import argparse
import json
import os
import platform
import re
import shutil
import subprocess
import tempfile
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

EXIT_OK = 0
EXIT_FAILED = 1
EXIT_APPLIED_PENDING = 2
EXIT_REFUSED = 3

TRACKED_USER_ENV_VARS = (
    "PYTHONUTF8",
    "PYTHONIOENCODING",
    "RIPGREP_CONFIG_PATH",
    "UV_CACHE_DIR",
    "DSH_PERMISSION_MODE",
)

# PowerShell helper snippets:
# 1) pick a non-colliding backup path without touching any pre-existing .hf-bak
# 2) compute uppercase SHA-256 via .NET (zero Microsoft.PowerShell.Utility module dependency on PS 5.1)
_PS_PICK_BAK = (
    "$pickBak = { param($fp) "
    "$c = $fp + '.hf-bak'; if (-not (Test-Path -LiteralPath $c)) { return $c }; "
    "$ts = (Get-Date).ToString('yyyyMMdd-HHmmss'); $c = $fp + '.hf-bak-' + $ts; $i = 1; "
    "while (Test-Path -LiteralPath $c) { $c = $fp + '.hf-bak-' + $ts + '-' + $i; $i++ }; return $c }"
)
_PS_GET_SHA256 = (
    "$getSha = { param($p) if (-not $p -or -not (Test-Path -LiteralPath $p)) { return $null }; "
    "$s = [System.Security.Cryptography.SHA256]::Create(); "
    "try { ([System.BitConverter]::ToString($s.ComputeHash([System.IO.File]::ReadAllBytes($p)))).Replace('-', '') } "
    "finally { $s.Dispose() } }"
)

UI: dict[str, dict[str, str]] = {
    "zh": {
        "diag_title": "Harness Foundry — 检查（Check / Diagnose）",
        "plan_title": "Harness Foundry — 规划与干跑（Plan / Dry-Run）",
        "verify_title": "Harness Foundry — 本地验证（Check --live / Verify）",
        "fix_list_title": "Harness Foundry — 待办优化项（Fix）",
        "fix_preview_title": "Harness Foundry — 单项预览（未修改）",
        "undo_list_title": "Harness Foundry — 可回滚项（Undo）",
        "undo_preview_title": "Harness Foundry — 回滚预览（未修改）",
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
        "uac_yes": "需管理员",
        "uac_wsl": "WSL 内",
        "ok": "已达标",
        "need": "待优化",
        "block": "P0 阻断",
        "skip": "跳过/未安装",
        "idle": "已休眠（零唤醒）",
        "next_diag": "下一步（严格零改动）：运行 `python -B -X utf8 scripts/hf.py fix --lang zh` 查看简明待办列表；**仅在用户明确同意具体某一项后，才运行 `fix <id> --apply`**。",
        "next_plan": "请勾选你想执行的条目或层级（推荐先做免 UAC 的 `user` 层），严禁未经用户批准直接修改宿主机配置；执行后可用 `python -B -X utf8 scripts/hf.py check --live --lang zh` 本地验证。",
        "no_items": "当前无待优化项，环境已达标。",
        "no_undo_items": "当前没有可回滚的状态记录（`~/.hf-state-*.json`）。",
        "check_lbl": "预检/干跑",
        "apply_lbl": "落地操作",
        "rollback_lbl": "精确回滚",
        "verify_lbl": "验收命令",
        "reopen_hint": "提示：如本次修改或还原了用户级环境变量或 PATH，请重开终端或重启 AI Agent 会话以使新值生效。",
    },
    "en": {
        "diag_title": "Harness Foundry — Check / Diagnose",
        "plan_title": "Harness Foundry — Progressive Plan / Dry-Run",
        "verify_title": "Harness Foundry — Local Live Verify",
        "fix_list_title": "Harness Foundry — Pending Fix Items",
        "fix_preview_title": "Harness Foundry — Single-Item Preview (No Changes Made)",
        "undo_list_title": "Harness Foundry — Rollbackable Items (Undo)",
        "undo_preview_title": "Harness Foundry — Rollback Preview (No Changes Made)",
        "os_lbl": "Environment",
        "ram_lbl": "Physical RAM",
        "harnesses_lbl": "Detected Harnesses",
        "none": "None",
        "tier_col": "Tier",
        "step_col": "Module",
        "status_col": "Status",
        "uac_col": "Privilege",
        "detail_col": "Detail",
        "uac_no": "No",
        "uac_yes": "Admin",
        "uac_wsl": "Inside WSL",
        "ok": "Ready",
        "need": "Needs Action",
        "block": "P0 Blocker",
        "skip": "Skipped / Absent",
        "idle": "Stopped (Zero-Wakeup)",
        "next_diag": "Next (strictly zero mutations): run `python -B -X utf8 scripts/hf.py fix --lang en` to list pending items; **add `--apply` ONLY after the user approves a specific `<id>`**.",
        "next_plan": "Let the user choose which tier/items to apply (start with zero-UAC `user` tier if unsure). Never mutate host configs without approval; verify with `python -B -X utf8 scripts/hf.py check --live --lang en`.",
        "no_items": "No pending optimization items; workstation is already clean.",
        "no_undo_items": "No rollbackable state records found (`~/.hf-state-*.json`).",
        "check_lbl": "Check / Dry-Run",
        "apply_lbl": "Apply",
        "rollback_lbl": "Rollback",
        "verify_lbl": "Verify",
        "reopen_hint": "Note: if User-scope environment variables or PATH changed, reopen your terminal or restart your AI Agent session so existing processes pick up the new values.",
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


def _get_home_dir() -> Path:
    up = os.environ.get("USERPROFILE", "").strip()
    if up:
        return Path(up)
    hm = os.environ.get("HOME", "").strip()
    if hm:
        return Path(hm)
    return Path.home()


def build_rollback_script(step_id: str) -> str | None:
    """Single source of truth for state-backed PowerShell rollback scripts (shared by `plan` and `undo`)."""
    if step_id == "step3_encoding_git":
        return "\n".join([
            "$homeDir = if ($env:USERPROFILE) { $env:USERPROFILE } else { $HOME }",
            "$stFile = Join-Path $homeDir '.hf-state-step3_encoding_git.json'",
            "$persistUser = ($env:OS -eq 'Windows_NT' -and $env:HF_PROCESS_ENV_ONLY -ne '1')",
            "if (Test-Path -LiteralPath $stFile) {",
            "  $st = [System.IO.File]::ReadAllText($stFile, [System.Text.Encoding]::UTF8) | ConvertFrom-Json",
            "  foreach ($g in @($st.changed_git)) {",
            "    if ($null -eq $g -or -not $g.key) { continue }",
            "    if ($g.existed) { git config --global $g.key $g.orig } else { git config --global --unset $g.key }",
            "    if ($LASTEXITCODE -ne 0) { throw ('EXTERNAL_CMD_FAILED: git config restore failed for ' + $g.key + ' (exit ' + $LASTEXITCODE + ')') }",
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

    if step_id == "step2_search":
        return "\n".join([
            "$homeDir = if ($env:USERPROFILE) { $env:USERPROFILE } else { $HOME }",
            "$stFile = Join-Path $homeDir '.hf-state-step2_search.json'",
            "$persistUser = ($env:OS -eq 'Windows_NT' -and $env:HF_PROCESS_ENV_ONLY -ne '1')",
            _PS_GET_SHA256,
            "if (Test-Path -LiteralPath $stFile) {",
            "  $st = [System.IO.File]::ReadAllText($stFile, [System.Text.Encoding]::UTF8) | ConvertFrom-Json",
            "  if ($st.rg_cfg_mod -and $st.rg_cfg_path) {",
            "    $rgExistsNow = Test-Path -LiteralPath $st.rg_cfg_path",
            "    $rgModified = [bool]$st.rg_user_edited",
            "    if (-not $rgModified) {",
            "      if ($rgExistsNow) {",
            "        $curRgSha = & $getSha $st.rg_cfg_path",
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
            "    if ($pkg) {",
            "      winget uninstall --id $pkg --accept-source-agreements",
            "      if ($LASTEXITCODE -ne 0) { throw ('EXTERNAL_CMD_FAILED: winget uninstall ' + $pkg + ' failed (exit ' + $LASTEXITCODE + ')') }",
            "    }",
            "  }",
            "  Remove-Item -LiteralPath $stFile -Force -ErrorAction SilentlyContinue",
            "}",
        ])

    if step_id == "step4_uv_rules":
        return "\n".join([
            "$homeDir = if ($env:USERPROFILE) { $env:USERPROFILE } else { $HOME }",
            "$stFile = Join-Path $homeDir '.hf-state-step4_uv_rules.json'",
            "$persistUser = ($env:OS -eq 'Windows_NT' -and $env:HF_PROCESS_ENV_ONLY -ne '1')",
            _PS_GET_SHA256,
            "if (Test-Path -LiteralPath $stFile) {",
            "  $st = [System.IO.File]::ReadAllText($stFile, [System.Text.Encoding]::UTF8) | ConvertFrom-Json",
            "  $entries = @()",
            "  $seen = @{}",
            "  if ($null -ne $st.PSObject.Properties['agents_created_list'] -and $null -ne $st.agents_created_list) {",
            "    foreach ($a in @($st.agents_created_list)) {",
            "      if ($null -ne $a -and $a.path -and -not $seen.ContainsKey([string]$a.path)) {",
            "        $seen[[string]$a.path] = $true",
            "        $shaVal = if ($null -ne $a.post_sha256) { [string]$a.post_sha256 } else { '' }",
            "        $entries += @{path=[string]$a.path; post_sha256=$shaVal}",
            "      }",
            "    }",
            "  }",
            "  if ($null -ne $st.PSObject.Properties['agents_created'] -and $st.agents_created -and -not $seen.ContainsKey([string]$st.agents_created)) {",
            "    $seen[[string]$st.agents_created] = $true",
            "    $shaLegacy = if ($null -ne $st.PSObject.Properties['agents_post_sha256'] -and $st.agents_post_sha256) { [string]$st.agents_post_sha256 } else { '' }",
            "    $entries += @{path=[string]$st.agents_created; post_sha256=$shaLegacy}",
            "  }",
            "  $remainingAgents = @()",
            "  $modifiedAgents = @()",
            "  foreach ($a in $entries) {",
            "    if (Test-Path -LiteralPath $a.path) {",
            "      $curAgentsSha = & $getSha $a.path",
            "      if (-not $a.post_sha256 -or $curAgentsSha -ne $a.post_sha256) {",
            "        $remainingAgents += $a",
            "        $modifiedAgents += [string]$a.path",
            "        Write-Warning (\"Rollback stopped: '\" + $a.path + \"' was modified after apply; refusing to delete or overwrite it. State kept at '\" + $stFile + \"'.\")",
            "      } else {",
            "        Remove-Item -LiteralPath $a.path -Force -ErrorAction SilentlyContinue",
            "      }",
            "    }",
            "  }",
            "  if ($modifiedAgents.Count -gt 0) {",
            "    $newSt = @{installed_pkgs=@($st.installed_pkgs); uv_env_user_mod=[bool]$st.uv_env_user_mod; uv_env_proc_mod=[bool]$st.uv_env_proc_mod; orig_user_uv=$st.orig_user_uv; orig_proc_uv=$st.orig_proc_uv; agents_created=[string]$remainingAgents[0].path; agents_post_sha256=[string]$remainingAgents[0].post_sha256; agents_created_list=@($remainingAgents)}",
            "    [System.IO.File]::WriteAllText($stFile, ($newSt | ConvertTo-Json -Depth 5), (New-Object System.Text.UTF8Encoding($false)))",
            "    throw ('ROLLBACK_ABORTED_MODIFIED_FILE: ' + ($modifiedAgents -join ', '))",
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
            "  foreach ($pkg in @($st.installed_pkgs)) {",
            "    if ($pkg) {",
            "      winget uninstall --id $pkg --accept-source-agreements",
            "      if ($LASTEXITCODE -ne 0) { throw ('EXTERNAL_CMD_FAILED: winget uninstall ' + $pkg + ' failed (exit ' + $LASTEXITCODE + ')') }",
            "    }",
            "  }",
            "  Remove-Item -LiteralPath $stFile -Force -ErrorAction SilentlyContinue",
            "}",
        ])

    if step_id == "reconcile_user_drifts":
        return "\n".join([
            "$homeDir = if ($env:USERPROFILE) { $env:USERPROFILE } else { $HOME }",
            "$stFile = Join-Path $homeDir '.hf-state-reconcile_user_drifts.json'",
            _PS_GET_SHA256,
            "if (Test-Path -LiteralPath $stFile) {",
            "  $st = [System.IO.File]::ReadAllText($stFile, [System.Text.Encoding]::UTF8) | ConvertFrom-Json",
            "  $remaining = @()",
            "  $modifiedFiles = @()",
            "  foreach ($t in @($st.tracked)) {",
            "    if ($null -eq $t -or -not $t.path) { continue }",
            "    $wasTouched = if ($null -ne $t.PSObject.Properties['modified']) { [bool]$t.modified } else { $true }",
            "    if (-not $wasTouched) { continue }",
            "    $curEx = Test-Path -LiteralPath $t.path",
            "    $curSha = & $getSha $t.path",
            "    $hasPostFields = ($null -ne $t.PSObject.Properties['post_existed'])",
            "    $isMod = [bool]($null -ne $t.PSObject.Properties['user_edited'] -and $t.user_edited)",
            "    if (-not $isMod -and $hasPostFields) {",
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

    if step_id == "harness_dsh":
        return "\n".join([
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

    return None


def _item_changes_summary(it: dict[str, Any], lang: str) -> str:
    zh = lang == "zh"
    sid = str(it.get("id", ""))
    mapping_zh = {
        "step1_shell": "安装系统级 PowerShell 7.6.10 MSI（Program Files）",
        "step2_search": "按需装 rg/fd；写入/追加 .ripgreprc 与 RIPGREP_CONFIG_PATH",
        "step3_encoding_git": "Git 全局缓存/编码 4 键 + PYTHONUTF8/PYTHONIOENCODING",
        "step4_uv_rules": "按需装 uv、设 UV_CACHE_DIR（传 --target-repo 时检查 AGENTS.md）",
        "reconcile_user_drifts": "按需修复 WorkBuddy skillOverrides 与 .wslconfig 分节键",
        "admin_sandbox_acl_hardening": "按需镜像至 C:\\Tools\\bin 并断继承加固只读 ACL",
        "step5_wsl2": "在选定 WSL2 发行版内按指南调优 /etc/wsl.conf 与工具链",
        "harness_dsh": "设用户级 DSH_PERMISSION_MODE=workspace-write",
    }
    mapping_en = {
        "step1_shell": "Install system-wide PowerShell 7.6.10 MSI (Program Files)",
        "step2_search": "Install rg/fd if missing; update .ripgreprc & RIPGREP_CONFIG_PATH",
        "step3_encoding_git": "4 Git global cache/UTF-8 keys + PYTHONUTF8/PYTHONIOENCODING",
        "step4_uv_rules": "Install uv if missing, set UV_CACHE_DIR (+ check target AGENTS.md)",
        "reconcile_user_drifts": "Heal WorkBuddy skillOverrides & .wslconfig sections",
        "admin_sandbox_acl_hardening": "Opt-in C:\\Tools\\bin mirror + non-inheriting RX ACL",
        "step5_wsl2": "Tune /etc/wsl.conf & native tools inside chosen WSL2 distro",
        "harness_dsh": "Set User-scope DSH_PERMISSION_MODE=workspace-write",
    }
    m = mapping_zh if zh else mapping_en
    if sid in m:
        return m[sid]
    return "按对应 Harness 专页手动备份并调整配置" if zh else "Follow harness guide with manual backup"


def _item_purpose_short(it: dict[str, Any], lang: str) -> str:
    zh = lang == "zh"
    sid = str(it.get("id", ""))
    mapping_zh = {
        "step1_shell": "规避每用户 MSIX 在沙箱内的 Error 5 拒绝访问",
        "step2_search": "现代检索提速并截断超长行防爆上下文",
        "step3_encoding_git": "消除 UTF-8 乱码与中文路径转义，启用 Git 文件缓存",
        "step4_uv_rules": "同卷硬链接缓存免告警并规范目标仓库 AGENTS.md",
        "reconcile_user_drifts": "自动备份并修复用户态配置漂移",
        "admin_sandbox_acl_hardening": "仅 Codex 沙箱读不到工具时按需启用，非默认步骤",
        "step5_wsl2": "WSL2 ext4 边界与 /mnt/ PATH 净化",
        "harness_dsh": "防止 DSH 默认回落全权限",
    }
    mapping_en = {
        "step1_shell": "Eliminate per-user MSIX Error 5 inside Windows sandboxes",
        "step2_search": "Fast search + truncate minified long lines",
        "step3_encoding_git": "UTF-8 Python I/O + Git fscache/quotepath/longpaths",
        "step4_uv_rules": "Same-volume uv hardlink cache + concise target AGENTS.md",
        "reconcile_user_drifts": "Backup & heal user-scope config drifts",
        "admin_sandbox_acl_hardening": "Opt-in only when Codex sandbox cannot read tools",
        "step5_wsl2": "WSL2 ext4 boundary & /mnt/ PATH cleanup",
        "harness_dsh": "Prevent DSH defaulting to danger-full-access",
    }
    m = mapping_zh if zh else mapping_en
    return m.get(sid, str(it.get("title", sid)))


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
    diag_verify = f"python -B -X utf8 scripts/hf.py check --lang {lang}{diag_suffix}"
    detected_ids = {h.get("id") for h in st.get("step6_harnesses", {}).get("detected", [])}
    codex_detected = "codex" in detected_ids or (_get_home_dir() / ".codex").exists()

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
            "    if ($LASTEXITCODE -ne 0) { throw ('EXTERNAL_CMD_FAILED: git config --global ' + $p.k + ' failed (exit ' + $LASTEXITCODE + ')') }",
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
            "rollback": build_rollback_script("step3_encoding_git"),
            "verify_cmd": diag_verify,
        })

    # 3. Step 2 (user): rg / fd / .ripgreprc (state-merging + non-colliding backup + append-only + pre-rollback SHA-256 guard)
    s2 = st["step2_search"]
    if s2["checks_passed"] < s2["checks_total"]:
        step2_lines = [
            "$homeDir = if ($env:USERPROFILE) { $env:USERPROFILE } else { $HOME }",
            "$stFile = Join-Path $homeDir '.hf-state-step2_search.json'",
            "$persistUser = ($env:OS -eq 'Windows_NT' -and $env:HF_PROCESS_ENV_ONLY -ne '1')",
            _PS_PICK_BAK,
            _PS_GET_SHA256,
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
            "$saveStep2 = { if ($null -ne $prev -or $installedPkgs.Count -gt 0 -or $rgCfgMod -or $rgEnvUserMod -or $rgEnvProcMod) { [System.IO.File]::WriteAllText($stFile, (@{installed_pkgs=@($installedPkgs); rg_cfg_mod=$rgCfgMod; rg_cfg_existed=$rgCfgExisted; rg_cfg_path=$rgCfgPath; rg_cfg_bak=$rgCfgBak; rg_post_sha256=$rgPostSha; rg_user_edited=$rgUserEdited; rg_env_user_mod=$rgEnvUserMod; rg_env_proc_mod=$rgEnvProcMod; orig_user_rg_env=$origUserRgEnv; orig_proc_rg_env=$origProcRgEnv} | ConvertTo-Json -Depth 4), (New-Object System.Text.UTF8Encoding($false))) } }",
        ]
        if not s2.get("rg_found"):
            step2_lines.extend([
                "winget install --id BurntSushi.ripgrep.MSVC --accept-source-agreements --accept-package-agreements",
                "$wRc = $LASTEXITCODE",
                "if ($wRc -eq 0) { if (-not ($installedPkgs -contains 'BurntSushi.ripgrep.MSVC')) { $installedPkgs += 'BurntSushi.ripgrep.MSVC' } } else { & $saveStep2; throw ('EXTERNAL_CMD_FAILED: winget install BurntSushi.ripgrep.MSVC failed (exit ' + $wRc + ')') }",
            ])
        if not s2.get("fd_found"):
            step2_lines.extend([
                "winget install --id sharkdp.fd --accept-source-agreements --accept-package-agreements",
                "$wRc = $LASTEXITCODE",
                "if ($wRc -eq 0) { if (-not ($installedPkgs -contains 'sharkdp.fd')) { $installedPkgs += 'sharkdp.fd' } } else { & $saveStep2; throw ('EXTERNAL_CMD_FAILED: winget install sharkdp.fd failed (exit ' + $wRc + ')') }",
            ])
        if not s2.get("ripgreprc_max_columns"):
            step2_lines.extend([
                "$curUserRgEnv = if ($persistUser) { [Environment]::GetEnvironmentVariable('RIPGREP_CONFIG_PATH','User') } else { $null }",
                "$curProcRgEnv = [Environment]::GetEnvironmentVariable('RIPGREP_CONFIG_PATH','Process')",
                "if (-not $rgCfgPath) {",
                "  $rgCfgPath = if ($curProcRgEnv) { $curProcRgEnv } elseif ($curUserRgEnv) { $curUserRgEnv } else { Join-Path $homeDir '.ripgreprc' }",
                "  $rgCfgExisted = Test-Path -LiteralPath $rgCfgPath",
                "}",
                "if ($rgCfgMod -and $rgPostSha -and (Test-Path -LiteralPath $rgCfgPath)) {",
                "  if ((& $getSha $rgCfgPath) -ne $rgPostSha) { $rgUserEdited = $true }",
                "}",
                "if (Test-Path -LiteralPath $rgCfgPath) {",
                "  $curTxt = [System.IO.File]::ReadAllText($rgCfgPath, [System.Text.Encoding]::UTF8)",
                "  $addLines = @()",
                "  if ($curTxt -notmatch '(?m)^\\s*--max-columns\\b') { $addLines += '--max-columns=150' }",
                "  if ($curTxt -notmatch '(?m)^\\s*--max-columns-preview\\b') { $addLines += '--max-columns-preview' }",
                "  if ($curTxt -notmatch '(?m)^\\s*--smart-case\\b') { $addLines += '--smart-case' }",
                "  if ($addLines.Count -gt 0) {",
                "    if ($rgCfgExisted -and -not $rgCfgBak) {",
                "      $rgCfgBak = & $pickBak $rgCfgPath",
                "      [System.IO.File]::Copy($rgCfgPath, $rgCfgBak, $true)",
                "    }",
                "    $nl = if ($curTxt.Contains(\"`r`n\")) { \"`r`n\" } else { \"`n\" }",
                "    $sep = if ($curTxt.Length -gt 0 -and -not $curTxt.EndsWith(\"`n\")) { $nl } else { '' }",
                "    $newTxt = $curTxt + $sep + ($addLines -join $nl) + $nl",
                "    [System.IO.File]::WriteAllText($rgCfgPath, $newTxt, (New-Object System.Text.UTF8Encoding($false)))",
                "    $rgCfgMod = $true",
                "    if (-not $rgUserEdited) { $rgPostSha = & $getSha $rgCfgPath }",
                "  }",
                "} else {",
                "  [System.IO.File]::WriteAllText($rgCfgPath, \"--max-columns=150`n--max-columns-preview`n--smart-case`n\", (New-Object System.Text.UTF8Encoding($false)))",
                "  $rgCfgMod = $true",
                "  if (-not $rgUserEdited) { $rgPostSha = & $getSha $rgCfgPath }",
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
        step2_lines.append("& $saveStep2")
        codex_warn_zh = (
            " 注意：检测到 Codex——每用户 WinGet 目录（%LOCALAPPDATA%）在 Codex elevated 沙箱内不可读且可能遮蔽内置 rg，仅在沙箱读不到工具时按需启用 `--tier admin` 镜像至 C:\\Tools\\bin。"
            if codex_detected
            else ""
        )
        codex_warn_en = (
            " Note: Codex detected — per-user WinGet rg under %LOCALAPPDATA% is unreadable inside Codex elevated sandbox; opt into `--tier admin` MachineToolMirror to C:\\Tools\\bin only when sandbox cannot read tools."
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
                ("用 rg/fd 替代慢速递归遍历；已有 .ripgreprc 会先另存独立备份并只追加缺的参数，重复执行保留首次原值，回滚前校验文件是否被用户改动过。" + codex_warn_zh)
                if zh
                else ("Replace slow recursive scans with rg/fd; backs up existing .ripgreprc to a non-colliding backup path and appends only missing options, merges state on re-apply, and checks for post-apply user edits before rollback." + codex_warn_en)
            ),
            "check_cmd": "where.exe rg; where.exe fd; [Environment]::GetEnvironmentVariable('RIPGREP_CONFIG_PATH','User')",
            "apply_cmd": "\n".join(step2_lines),
            "rollback": build_rollback_script("step2_search"),
            "verify_cmd": diag_verify,
        })

    # 4. Step 4 (user, Zero-UAC): uv + UV_CACHE_DIR + optional target-repo <100-line AGENTS.md (records EVERY created AGENTS.md in list!)
    s4 = st["step4_uv_rules"]
    if s4["checks_passed"] < s4["checks_total"]:
        step4_manual_required = False
        step4_lines = [
            "$homeDir = if ($env:USERPROFILE) { $env:USERPROFILE } else { $HOME }",
            "$stFile = Join-Path $homeDir '.hf-state-step4_uv_rules.json'",
            "$persistUser = ($env:OS -eq 'Windows_NT' -and $env:HF_PROCESS_ENV_ONLY -ne '1')",
            _PS_GET_SHA256,
            "$prev = if (Test-Path -LiteralPath $stFile) { [System.IO.File]::ReadAllText($stFile, [System.Text.Encoding]::UTF8) | ConvertFrom-Json } else { $null }",
            "$installedPkgs = @()",
            "if ($null -ne $prev -and $null -ne $prev.installed_pkgs) { foreach ($pk in @($prev.installed_pkgs)) { if ($pk -and -not ($installedPkgs -contains [string]$pk)) { $installedPkgs += [string]$pk } } }",
            "$uvEnvUserMod = [bool]($null -ne $prev -and $prev.uv_env_user_mod)",
            "$uvEnvProcMod = [bool]($null -ne $prev -and $prev.uv_env_proc_mod)",
            "$origUserUv = if ($uvEnvUserMod) { $prev.orig_user_uv } else { $null }",
            "$origProcUv = if ($uvEnvProcMod) { $prev.orig_proc_uv } else { $null }",
            "$agentsList = @()",
            "$agentsSeen = @{}",
            "if ($null -ne $prev) {",
            "  if ($null -ne $prev.PSObject.Properties['agents_created_list'] -and $null -ne $prev.agents_created_list) {",
            "    foreach ($a in @($prev.agents_created_list)) {",
            "      if ($null -ne $a -and $a.path -and -not $agentsSeen.ContainsKey([string]$a.path)) {",
            "        $agentsSeen[[string]$a.path] = $true",
            "        $shaPrev = if ($null -ne $a.post_sha256) { [string]$a.post_sha256 } else { '' }",
            "        $agentsList += @{path=[string]$a.path; post_sha256=$shaPrev}",
            "      }",
            "    }",
            "  }",
            "  if ($null -ne $prev.PSObject.Properties['agents_created'] -and $prev.agents_created -and -not $agentsSeen.ContainsKey([string]$prev.agents_created)) {",
            "    $agentsSeen[[string]$prev.agents_created] = $true",
            "    $shaLeg = if ($null -ne $prev.PSObject.Properties['agents_post_sha256'] -and $prev.agents_post_sha256) { [string]$prev.agents_post_sha256 } else { '' }",
            "    $agentsList += @{path=[string]$prev.agents_created; post_sha256=$shaLeg}",
            "  }",
            "}",
            "$saveStep4 = { if ($null -ne $prev -or $installedPkgs.Count -gt 0 -or $uvEnvUserMod -or $uvEnvProcMod -or $agentsList.Count -gt 0) { $firstPath = if ($agentsList.Count -gt 0) { [string]$agentsList[0].path } else { '' }; $firstSha = if ($agentsList.Count -gt 0) { [string]$agentsList[0].post_sha256 } else { '' }; [System.IO.File]::WriteAllText($stFile, (@{installed_pkgs=@($installedPkgs); uv_env_user_mod=$uvEnvUserMod; uv_env_proc_mod=$uvEnvProcMod; orig_user_uv=$origUserUv; orig_proc_uv=$origProcUv; agents_created=$firstPath; agents_post_sha256=$firstSha; agents_created_list=@($agentsList)} | ConvertTo-Json -Depth 5), (New-Object System.Text.UTF8Encoding($false))) } }",
        ]
        if not s4.get("uv_found"):
            step4_lines.extend([
                "winget install --id astral-sh.uv --accept-source-agreements --accept-package-agreements",
                "$wRc = $LASTEXITCODE",
                "if ($wRc -eq 0) { if (-not ($installedPkgs -contains 'astral-sh.uv')) { $installedPkgs += 'astral-sh.uv' } } else { & $saveStep4; throw ('EXTERNAL_CMD_FAILED: winget install astral-sh.uv failed (exit ' + $wRc + ')') }",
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
                        "  if (-not $agentsSeen.ContainsKey($agentsFile)) {",
                        "    $agentsSeen[$agentsFile] = $true",
                        "    $agentsList += @{path=$agentsFile; post_sha256=(& $getSha $agentsFile)}",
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
        step4_lines.append("& $saveStep4")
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
            "rollback": build_rollback_script("step4_uv_rules"),
            "verify_cmd": diag_verify,
        })

    # 5. User-scope reconciler self-heal drifts (ONLY drifts reconciled by `reconcile.py --mode apply-user`: WorkBuddy skillOverrides, .wslconfig)
    user_drifts = [
        d for d in plan_report.get("drifts", [])
        if d.get("scope") == "user"
        and (
            (d.get("domain") == "workbuddy" and d.get("id") == "skill_overrides")
            or d.get("domain") == "wslconfig"
        )
    ]
    if user_drifts:
        drift_ids = ", ".join(f"{d['domain']}.{d['id']}" for d in user_drifts)
        rec_apply = "\n".join([
            "$homeDir = if ($env:USERPROFILE) { $env:USERPROFILE } else { $HOME }",
            "$stFile = Join-Path $homeDir '.hf-state-reconcile_user_drifts.json'",
            "$prev = if (Test-Path -LiteralPath $stFile) { [System.IO.File]::ReadAllText($stFile, [System.Text.Encoding]::UTF8) | ConvertFrom-Json } else { $null }",
            "$bakDir = if ($null -ne $prev -and $prev.bak_dir) { [string]$prev.bak_dir } else { Join-Path $homeDir '.hf-reconcile-bak' }",
            _PS_GET_SHA256,
            _PS_PICK_BAK,
            "$trackedMap = @{}",
            "if ($null -ne $prev -and $null -ne $prev.tracked) {",
            "  foreach ($t in @($prev.tracked)) {",
            "    if ($null -ne $t -and $t.path) {",
            "      $psha = if ($null -ne $t.PSObject.Properties['post_sha256'] -and $null -ne $t.post_sha256) { [string]$t.post_sha256 } else { $null }",
            "      $pmod = if ($null -ne $t.PSObject.Properties['modified']) { [bool]$t.modified } else { $true }",
            "      $pPostEx = if ($null -ne $t.PSObject.Properties['post_existed']) { [bool]$t.post_existed } else { $false }",
            "      $pUserEd = if ($null -ne $t.PSObject.Properties['user_edited']) { [bool]$t.user_edited } else { $false }",
            "      $trackedMap[[string]$t.path] = @{path=[string]$t.path; existed=[bool]$t.existed; bak=[string]$t.bak; modified=$pmod; post_existed=$pPostEx; post_sha256=$psha; user_edited=$pUserEd}",
            "    }",
            "  }",
            "}",
            "$preSnap = @{}",
            "$stagedBaks = @{}",
            "foreach ($rel in @('.wslconfig', (Join-Path '.workbuddy' 'settings.json'))) {",
            "  $fp = Join-Path $homeDir $rel",
            "  $curEx = Test-Path -LiteralPath $fp",
            "  $curSha = & $getSha $fp",
            "  $preSnap[$fp] = @{existed=$curEx; sha=$curSha}",
            "  if (-not $trackedMap.ContainsKey($fp) -or -not $trackedMap[$fp].modified) {",
            "    $bak = ''",
            "    if ($curEx) {",
            "      $bak = & $pickBak $fp",
            "      [System.IO.File]::Copy($fp, $bak, $true)",
            "      $stagedBaks[$fp] = $bak",
            "    }",
            "    $trackedMap[$fp] = @{path=$fp; existed=$curEx; bak=$bak; modified=$false; post_existed=$curEx; post_sha256=$curSha; user_edited=$false}",
            "  } else {",
            "    if ($trackedMap[$fp].post_existed) {",
            "      if (-not $curEx -or $curSha -ne $trackedMap[$fp].post_sha256) { $trackedMap[$fp].user_edited = $true }",
            "    } elseif ($curEx) {",
            "      $trackedMap[$fp].user_edited = $true",
            "    }",
            "  }",
            "}",
            "[System.IO.File]::WriteAllText($stFile, (@{tracked=@($trackedMap.Values); bak_dir=$bakDir} | ConvertTo-Json -Depth 5), (New-Object System.Text.UTF8Encoding($false)))",
            "python -B -X utf8 scripts/reconcile.py --mode apply-user --approve --backup-dir $bakDir",
            "$recRc = $LASTEXITCODE",
            "foreach ($k in @($trackedMap.Keys)) {",
            "  $postEx = Test-Path -LiteralPath $k",
            "  $postSha = & $getSha $k",
            "  $preEx = $preSnap[$k].existed",
            "  $preSha = $preSnap[$k].sha",
            "  $changedNow = ($postEx -ne $preEx) -or ($postEx -and $postSha -ne $preSha)",
            "  if ($changedNow) { $trackedMap[$k].modified = $true }",
            "  if (-not $trackedMap[$k].modified) {",
            "    if ($stagedBaks.ContainsKey($k) -and $stagedBaks[$k]) { Remove-Item -LiteralPath $stagedBaks[$k] -Force -ErrorAction SilentlyContinue }",
            "    $trackedMap[$k].bak = ''",
            "  }",
            "  $trackedMap[$k].post_existed = $postEx",
            "  $trackedMap[$k].post_sha256 = $postSha",
            "}",
            "[System.IO.File]::WriteAllText($stFile, (@{tracked=@($trackedMap.Values); bak_dir=$bakDir} | ConvertTo-Json -Depth 5), (New-Object System.Text.UTF8Encoding($false)))",
            "if ($recRc -ne 0) { throw ('EXTERNAL_CMD_FAILED: reconcile.py --mode apply-user failed (exit ' + $recRc + ')') }",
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
            "rollback": build_rollback_script("reconcile_user_drifts"),
            "verify_cmd": "python -B -X utf8 scripts/reconcile.py --mode plan",
        })

    # 6. Admin-scope sandbox & ACL hardening (C:\Tools\bin mirror + /inheritance:r + ripgreprc) — opt-in only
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
            "verify_cmd": "python -B -X utf8 scripts/hf.py check --live --strict",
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
            "verify_cmd": f"python -B -X utf8 scripts/hf.py check --live --lang {lang}",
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
            h_rollback = build_rollback_script("harness_dsh")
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


def _resolve_powershell_exe() -> str | None:
    explicit = os.environ.get("HF_POWERSHELL_EXE", "").strip()
    if explicit:
        return shutil.which(explicit) or (explicit if Path(explicit).is_file() else None)
    return shutil.which("pwsh") or shutil.which("powershell.exe") or shutil.which("powershell")


def _run_ps_script(script_body: str, *, timeout: int = 120) -> tuple[int, str, str]:
    """Execute a PowerShell script via temporary UTF-8-with-BOM .ps1 file and always delete it afterward."""
    ps_exe = _resolve_powershell_exe()
    if not ps_exe:
        return 1, "", "No pwsh or powershell executable found on PATH"

    env_file = os.environ.get("HF_USER_ENV_FILE", "").strip()
    proc_only = os.environ.get("HF_PROCESS_ENV_ONLY") == "1"
    header = [
        "$ErrorActionPreference = 'Stop'",
        "try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}",
    ]
    footer: list[str] = []
    if proc_only and env_file:
        safe_ef = env_file.replace("'", "''")
        tracked_ps = ",".join(f"'{v}'" for v in TRACKED_USER_ENV_VARS)
        header.extend([
            f"$__hfEnvFile = '{safe_ef}'",
            "if (Test-Path -LiteralPath $__hfEnvFile) {",
            "  $__hfEnvObj = [System.IO.File]::ReadAllText($__hfEnvFile, [System.Text.Encoding]::UTF8) | ConvertFrom-Json",
            f"  foreach ($__k in @({tracked_ps})) {{",
            "    if ($null -ne $__hfEnvObj.PSObject.Properties[$__k] -and $null -ne $__hfEnvObj.$__k) {",
            "      [Environment]::SetEnvironmentVariable($__k, [string]$__hfEnvObj.$__k, 'Process')",
            "    }",
            "  }",
            "}",
            "try {",
        ])
        footer.extend([
            "} finally {",
            "  $__hfDump = @{}",
            f"  foreach ($__k in @({tracked_ps})) {{ $__hfDump[$__k] = [Environment]::GetEnvironmentVariable($__k, 'Process') }}",
            "  [System.IO.File]::WriteAllText($__hfEnvFile, ($__hfDump | ConvertTo-Json -Depth 3), (New-Object System.Text.UTF8Encoding($false)))",
            "}",
        ])

    full_script = "\r\n".join(header) + "\r\n" + script_body + "\r\n" + ("\r\n".join(footer) + "\r\n" if footer else "")
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", suffix=".ps1", prefix="hf_run_", encoding="utf-8-sig", delete=False) as tf:
            tf.write(full_script)
            tmp_path = Path(tf.name)
        p = subprocess.run(
            [ps_exe, "-NoLogo", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(tmp_path)],
            cwd=REPO_ROOT,
            capture_output=True,
            timeout=timeout,
        )
        out = p.stdout.decode("utf-8", errors="replace").strip()
        err = p.stderr.decode("utf-8", errors="replace").strip()
        return p.returncode, out, err
    except subprocess.TimeoutExpired:
        return 1, "", f"PowerShell execution timed out after {timeout}s"
    except OSError as exc:
        return 1, "", f"Failed to launch PowerShell ({ps_exe}): {exc}"
    finally:
        if tmp_path is not None:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass


def _discover_undo_states() -> list[dict[str, Any]]:
    """Scan ~/.hf-state-*.json passively (strictly zero-write) and summarize rollbackable items."""
    home = _get_home_dir()
    found: list[dict[str, Any]] = []
    if not home.is_dir():
        return found
    for st_file in sorted(home.glob(".hf-state-*.json")):
        stem = st_file.name[len(".hf-state-") : -len(".json")]
        if not stem:
            continue
        rb_script = build_rollback_script(stem)
        try:
            doc = json.loads(st_file.read_text(encoding="utf-8-sig", errors="replace"))
        except Exception as exc:
            doc = {"_parse_error": str(exc)}
        found.append({
            "id": stem,
            "state_file": str(st_file),
            "state_file_redacted": hf_common.redact(str(st_file)),
            "supported": rb_script is not None,
            "data": doc if isinstance(doc, dict) else {},
        })
    return found


def _summarize_undo_state(entry: dict[str, Any], lang: str) -> str:
    zh = lang == "zh"
    sid = entry["id"]
    d = entry.get("data") or {}
    if "_parse_error" in d:
        return f"状态文件解析异常: {d['_parse_error']}" if zh else f"State parse error: {d['_parse_error']}"
    parts: list[str] = []
    if sid == "step3_encoding_git":
        g_cnt = len(d.get("changed_git") or [])
        e_cnt = len(d.get("changed_env") or [])
        parts.append(f"还原 {g_cnt} 项 Git 配置、{e_cnt} 项环境变量" if zh else f"Restore {g_cnt} Git key(s), {e_cnt} env var(s)")
    elif sid == "step2_search":
        if d.get("rg_cfg_mod"):
            act = "还原 .ripgreprc 备份" if d.get("rg_cfg_existed") else "删除新建的 .ripgreprc"
            act_en = "restore .ripgreprc backup" if d.get("rg_cfg_existed") else "remove created .ripgreprc"
            parts.append(act if zh else act_en)
        if d.get("rg_env_user_mod") or d.get("rg_env_proc_mod"):
            parts.append("还原 RIPGREP_CONFIG_PATH" if zh else "restore RIPGREP_CONFIG_PATH")
        pkgs = [str(x) for x in (d.get("installed_pkgs") or []) if x]
        if pkgs:
            parts.append((f"卸载 {', '.join(pkgs)}" if zh else f"uninstall {', '.join(pkgs)}"))
    elif sid == "step4_uv_rules":
        ag_paths: list[str] = []
        for a in d.get("agents_created_list") or []:
            if isinstance(a, dict) and a.get("path") and str(a["path"]) not in ag_paths:
                ag_paths.append(str(a["path"]))
        if d.get("agents_created") and str(d["agents_created"]) not in ag_paths:
            ag_paths.append(str(d["agents_created"]))
        if ag_paths:
            parts.append((f"移除 {len(ag_paths)} 个新建 AGENTS.md" if zh else f"remove {len(ag_paths)} created AGENTS.md"))
        if d.get("uv_env_user_mod") or d.get("uv_env_proc_mod"):
            parts.append("还原 UV_CACHE_DIR" if zh else "restore UV_CACHE_DIR")
        pkgs = [str(x) for x in (d.get("installed_pkgs") or []) if x]
        if pkgs:
            parts.append((f"卸载 {', '.join(pkgs)}" if zh else f"uninstall {', '.join(pkgs)}"))
    elif sid == "reconcile_user_drifts":
        touched = []
        for t in d.get("tracked") or []:
            if not isinstance(t, dict) or not t.get("path"):
                continue
            if t.get("modified", True):
                touched.append(Path(str(t["path"])).name)
        if touched:
            parts.append((f"逐文件还原 {', '.join(touched)}" if zh else f"restore {', '.join(touched)}"))
        else:
            parts.append("清理空状态文件（无已改动文件）" if zh else "clean state file (no modified files)")
    elif sid == "harness_dsh":
        parts.append("还原 DSH_PERMISSION_MODE" if zh else "restore DSH_PERMISSION_MODE")
    if not parts:
        return "清理状态文件" if zh else "clean state record"
    return "；".join(parts) if zh else "; ".join(parts)


def _collect_state(args: argparse.Namespace) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], Path | None]:
    spec = json.loads(args.spec.read_text(encoding="utf-8"))
    target_repo = args.target_repo.resolve() if getattr(args, "target_repo", None) is not None else None
    snap = audit.collect_snapshot(
        REPO_ROOT,
        wsl_distro=getattr(args, "wsl_distro", ""),
        allow_wsl_wakeup=getattr(args, "allow_wsl_wakeup", False),
        target_repo=target_repo,
    )
    plan_rep = reconcile.evaluate_plan(spec)
    return spec, snap, plan_rep, target_repo


def cmd_diagnose(args: argparse.Namespace) -> int:
    lang = args.lang
    T = UI[lang]
    ed_info = get_windows_edition_info()
    _, snap, plan_rep, target_repo = _collect_state(args)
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

    if getattr(args, "out", None) is not None:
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


def cmd_check(args: argparse.Namespace) -> int:
    if getattr(args, "live", False):
        ver_args = argparse.Namespace(
            spec=args.spec,
            backend="local",
            strict=bool(getattr(args, "strict", False)),
            lang=args.lang,
            as_json=args.as_json,
        )
        return cmd_verify(ver_args)
    return cmd_diagnose(args)


def cmd_plan(args: argparse.Namespace) -> int:
    lang = args.lang
    T = UI[lang]
    _, snap, plan_rep, target_repo = _collect_state(args)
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


def cmd_fix(args: argparse.Namespace) -> int:
    lang = args.lang
    zh = lang == "zh"
    T = UI[lang]
    step_id = (args.step_id or "").strip()

    # Refuse `--apply` without an explicit single <id> (never support bulk "apply all")
    if args.apply and not step_id:
        msg = (
            "拒绝执行：`fix --apply` 必须指定单个步骤 `<id>`，不提供全部执行。请先运行 `python -B -X utf8 scripts/hf.py fix --lang zh` 选择具体一项。"
            if zh
            else "Refused: `fix --apply` requires a single `<id>` (no bulk apply-all). Run `python -B -X utf8 scripts/hf.py fix --lang en` first."
        )
        if args.as_json:
            print(json.dumps({"schema": "harness-foundry-fix/v2.7", "status": "refused", "reason": "missing_step_id", "message": msg}, indent=2, ensure_ascii=False))
        else:
            print(msg, file=sys.stderr)
        return EXIT_REFUSED

    _, snap, plan_rep, target_repo = _collect_state(args)
    items = build_progressive_plan(snap, plan_rep, tier=args.tier, lang=lang, target_repo=target_repo)
    tr_flag = f' --target-repo "{target_repo}"' if target_repo is not None else ""

    # Mode 1: `fix` (no <id>) -> compact summary table (<3 KB, ZERO script bodies!)
    if not step_id:
        compact_items = []
        for it in items:
            sid = it["id"]
            next_cmd = f"python -B -X utf8 scripts/hf.py fix {sid} --lang {lang}{tr_flag}"
            compact_items.append({
                "id": sid,
                "priority": it["priority"],
                "tier": it["tier"],
                "purpose": _item_purpose_short(it, lang),
                "changes": _item_changes_summary(it, lang),
                "requires_admin": bool(it["requires_admin"]),
                "manual_confirmation_required": bool(it.get("manual_confirmation_required")),
                "next_cmd": next_cmd,
            })
        if args.as_json:
            print(json.dumps({"schema": "harness-foundry-fix/v2.7", "mode": "list", "item_count": len(compact_items), "items": compact_items}, indent=2, ensure_ascii=False))
            return EXIT_OK

        print(f"## {T['fix_list_title']}\n")
        if not compact_items:
            print(f"- {T['no_items']}")
            return EXIT_OK
        if zh:
            print("| id | 作用 | 会改什么 | 管理员 | 下一条命令 |")
        else:
            print("| id | Purpose | Changes | Admin | Next Command |")
        print("|---|---|---|---|---|")
        for ci in compact_items:
            priv = T["uac_yes"] if ci["requires_admin"] else T["uac_no"]
            if ci["manual_confirmation_required"]:
                priv += " / 人工" if zh else " / Manual"
            print(f"| `{ci['id']}` | {ci['purpose']} | {ci['changes']} | {priv} | `hf.py fix {ci['id']}` |")
        if zh:
            print(f"\n> 预览单项：`python -B -X utf8 scripts/hf.py fix <id> --lang zh{tr_flag}`（加 `--show` 看完整脚本；仅经用户同意后加 `--apply`）。")
        else:
            print(f"\n> Preview one: `python -B -X utf8 scripts/hf.py fix <id> --lang en{tr_flag}` (add `--show` for full script; add `--apply` only after approval).")
        return EXIT_OK

    # Locate requested <id>
    target_item = next((it for it in items if it["id"] == step_id), None)
    known_ids = {
        "step1_shell", "step2_search", "step3_encoding_git", "step4_uv_rules",
        "reconcile_user_drifts", "admin_sandbox_acl_hardening", "step5_wsl2",
        "harness_dsh", "harness_codex", "harness_antigravity", "harness_workbuddy", "harness_opencode",
    }
    if target_item is None:
        if step_id in known_ids:
            msg = (
                f"`{step_id}` 当前已达标，无需执行。" if zh else f"`{step_id}` is already compliant; nothing to apply."
            )
            if args.as_json:
                print(json.dumps({"schema": "harness-foundry-fix/v2.7", "id": step_id, "status": "already_compliant", "message": msg}, indent=2, ensure_ascii=False))
            else:
                print(msg)
            return EXIT_OK
        msg = (
            f"错误：未找到待办项 `{step_id}`。请先运行 `python -B -X utf8 scripts/hf.py fix --lang zh` 查看有效 id。"
            if zh
            else f"Error: unknown fix item `{step_id}`. Run `python -B -X utf8 scripts/hf.py fix --lang en` to list valid IDs."
        )
        if args.as_json:
            print(json.dumps({"schema": "harness-foundry-fix/v2.7", "id": step_id, "status": "refused", "reason": "unknown_id", "message": msg}, indent=2, ensure_ascii=False))
        else:
            print(msg, file=sys.stderr)
        return EXIT_REFUSED

    # Mode 2: `fix <id>` (preview, strictly zero-write)
    if not args.apply:
        can_auto = (not target_item["requires_admin"]) and (not target_item.get("manual_confirmation_required"))
        next_action = (
            f"python -B -X utf8 scripts/hf.py fix {step_id} --apply --lang {lang}{tr_flag}"
            if can_auto
            else ("需手动确认/管理员权限，--apply 将拒绝自动执行" if zh else "Requires admin or manual confirmation; --apply will refuse")
        )
        if args.as_json:
            out_doc: dict[str, Any] = {
                "schema": "harness-foundry-fix/v2.7",
                "mode": "preview",
                "id": step_id,
                "title": target_item["title"],
                "purpose": _item_purpose_short(target_item, lang),
                "changes": _item_changes_summary(target_item, lang),
                "requires_admin": bool(target_item["requires_admin"]),
                "manual_confirmation_required": bool(target_item.get("manual_confirmation_required")),
                "can_apply": can_auto,
                "next_cmd": next_action,
            }
            if args.show:
                out_doc["apply_cmd"] = target_item["apply_cmd"]
                out_doc["rollback"] = target_item["rollback"]
            print(json.dumps(out_doc, indent=2, ensure_ascii=False))
            return EXIT_OK

        priv = T["uac_yes"] if target_item["requires_admin"] else T["uac_no"]
        if target_item.get("manual_confirmation_required"):
            priv += " · 需人工确认" if zh else " · Manual confirmation"
        print(f"## {T['fix_preview_title']}: `{step_id}`\n")
        print(f"- **{'项目' if zh else 'Item'}**: {target_item['title']} (`{target_item['priority']}` / {priv})")
        print(f"- **{'作用' if zh else 'Purpose'}**: {target_item['why']}")
        print(f"- **{'会改什么' if zh else 'Changes'}**: {_item_changes_summary(target_item, lang)}")
        if args.show:
            print(f"- **{T['apply_lbl']}**:\n```powershell\n{target_item['apply_cmd']}\n```")
            if "\n" in str(target_item["rollback"]):
                print(f"- **{T['rollback_lbl']}**:\n```powershell\n{target_item['rollback']}\n```")
            else:
                print(f"- **{T['rollback_lbl']}**: {target_item['rollback']}")
        else:
            print(f"- **{'查看完整脚本' if zh else 'Show full script'}**: `python -B -X utf8 scripts/hf.py fix {step_id} --show --lang {lang}{tr_flag}`")
        print(f"- **{'下一步' if zh else 'Next'}**: `{next_action}`")
        return EXIT_OK

    # Mode 3: `fix <id> --apply`
    if target_item["requires_admin"] or target_item.get("manual_confirmation_required"):
        reasons = []
        if target_item["requires_admin"]:
            reasons.append("需要管理员权限（UAC）" if zh else "requires Administrator (UAC) elevation")
        if target_item.get("manual_confirmation_required"):
            reasons.append("需要人工核对确认（例如合并已有规则文件或按需配置）" if zh else "requires manual confirmation (e.g. merging existing rule files or opt-in review)")
        reason_str = "；".join(reasons) if zh else "; ".join(reasons)
        if args.as_json:
            print(json.dumps({
                "schema": "harness-foundry-fix/v2.7",
                "mode": "apply",
                "id": step_id,
                "status": "refused",
                "reason": reason_str,
                "requires_admin": bool(target_item["requires_admin"]),
                "manual_confirmation_required": bool(target_item.get("manual_confirmation_required")),
                "manual_command": target_item["apply_cmd"],
            }, indent=2, ensure_ascii=False))
        else:
            print(f"## {'拒绝自动执行' if zh else 'Refused to Auto-Apply'}: `{step_id}`\n", file=sys.stderr)
            print(f"- **{'原因' if zh else 'Reason'}**: {reason_str}", file=sys.stderr)
            print(f"- **{'手动参考命令' if zh else 'Manual command'}**:\n```powershell\n{target_item['apply_cmd']}\n```", file=sys.stderr)
        return EXIT_REFUSED

    # Execute existing apply_cmd verbatim via temporary UTF-8-with-BOM .ps1
    rc, stdout_txt, stderr_txt = _run_ps_script(str(target_item["apply_cmd"]))
    if rc != 0:
        if args.as_json:
            print(json.dumps({
                "schema": "harness-foundry-fix/v2.7",
                "mode": "apply",
                "id": step_id,
                "status": "failed",
                "ps_exit_code": rc,
                "stdout": hf_common.redact(stdout_txt),
                "stderr": hf_common.redact(stderr_txt),
            }, indent=2, ensure_ascii=False))
        else:
            print(f"## {'执行失败' if zh else 'Apply Failed'}: `{step_id}` (exit={rc})\n", file=sys.stderr)
            if stderr_txt:
                print(hf_common.redact(stderr_txt), file=sys.stderr)
            if stdout_txt:
                print(hf_common.redact(stdout_txt))
        return EXIT_FAILED

    # Automatic fresh re-check (reads updated User-scope environment variables via hf_common.read_effective_env)
    _, snap_after, plan_after, _ = _collect_state(args)
    items_after = build_progressive_plan(snap_after, plan_after, tier="all", lang=lang, target_repo=target_repo)
    still_pending = any(it["id"] == step_id for it in items_after)
    exit_code = EXIT_APPLIED_PENDING if still_pending else EXIT_OK
    status_str = "applied_pending" if still_pending else "done"

    if args.as_json:
        print(json.dumps({
            "schema": "harness-foundry-fix/v2.7",
            "mode": "apply",
            "id": step_id,
            "status": status_str,
            "item_still_pending": still_pending,
            "remaining_pending_ids": [it["id"] for it in items_after],
            "reopen_terminal_hint": T["reopen_hint"],
            "undo_cmd": f"python -B -X utf8 scripts/hf.py undo {step_id} --apply --lang {lang}",
        }, indent=2, ensure_ascii=False))
        return exit_code

    if still_pending:
        hdr = f"已执行但仍有待办：`{step_id}`" if zh else f"Applied, Still Pending: `{step_id}`"
    else:
        hdr = f"已完成并通过复查：`{step_id}`" if zh else f"Applied & Verified: `{step_id}`"
    print(f"## {hdr}\n")
    print(f"- **{'复查结果' if zh else 'Re-check'}**: `status={status_str}` · `remaining_pending={len(items_after)}`")
    print(f"- **{'回滚命令' if zh else 'Undo'}**: `python -B -X utf8 scripts/hf.py undo {step_id} --apply --lang {lang}`")
    print(f"- {T['reopen_hint']}")
    return exit_code


def cmd_undo(args: argparse.Namespace) -> int:
    lang = args.lang
    zh = lang == "zh"
    T = UI[lang]
    step_id = (args.step_id or "").strip()

    if args.apply and not step_id:
        msg = (
            "拒绝执行：`undo --apply` 必须指定单个步骤 `<id>`。请先运行 `python -B -X utf8 scripts/hf.py undo --lang zh` 查看可回滚项。"
            if zh
            else "Refused: `undo --apply` requires a single `<id>`. Run `python -B -X utf8 scripts/hf.py undo --lang en` first."
        )
        if args.as_json:
            print(json.dumps({"schema": "harness-foundry-undo/v2.7", "status": "refused", "reason": "missing_step_id", "message": msg}, indent=2, ensure_ascii=False))
        else:
            print(msg, file=sys.stderr)
        return EXIT_REFUSED

    states = _discover_undo_states()

    # Mode 1: `undo` (no <id>) -> list all rollbackable ~/.hf-state-*.json records
    if not step_id:
        summary_list = [
            {
                "id": e["id"],
                "supported": e["supported"],
                "state_file": e["state_file_redacted"],
                "summary": _summarize_undo_state(e, lang),
                "next_cmd": f"python -B -X utf8 scripts/hf.py undo {e['id']} --lang {lang}",
            }
            for e in states
        ]
        if args.as_json:
            print(json.dumps({"schema": "harness-foundry-undo/v2.7", "mode": "list", "item_count": len(summary_list), "items": summary_list}, indent=2, ensure_ascii=False))
            return EXIT_OK

        print(f"## {T['undo_list_title']}\n")
        if not summary_list:
            print(f"- {T['no_undo_items']}")
            return EXIT_OK
        if zh:
            print("| id | 可还原内容 | 下一条命令 |")
        else:
            print("| id | Will Restore | Next Command |")
        print("|---|---|---|")
        for it in summary_list:
            print(f"| `{it['id']}` | {it['summary']} | `hf.py undo {it['id']}` |")
        return EXIT_OK

    entry = next((e for e in states if e["id"] == step_id), None)
    if entry is None:
        msg = (
            f"未找到 `{step_id}` 的回滚状态文件（`~/.hf-state-{step_id}.json`）。"
            if zh
            else f"No rollback state file found for `{step_id}` (`~/.hf-state-{step_id}.json`)."
        )
        if args.as_json:
            print(json.dumps({"schema": "harness-foundry-undo/v2.7", "id": step_id, "status": "refused", "reason": "no_state_file", "message": msg}, indent=2, ensure_ascii=False))
        else:
            print(msg, file=sys.stderr)
        return EXIT_REFUSED

    rb_script = build_rollback_script(step_id)
    if rb_script is None:
        msg = (
            f"不支持自动回滚未知状态 `{step_id}`（状态文件：`{entry['state_file_redacted']}`）。"
            if zh
            else f"No automated rollback script defined for `{step_id}` (state: `{entry['state_file_redacted']}`)."
        )
        if args.as_json:
            print(json.dumps({"schema": "harness-foundry-undo/v2.7", "id": step_id, "status": "refused", "reason": "unsupported_step", "message": msg}, indent=2, ensure_ascii=False))
        else:
            print(msg, file=sys.stderr)
        return EXIT_REFUSED

    # Mode 2: `undo <id>` (preview, strictly zero-write)
    if not args.apply:
        desc = _summarize_undo_state(entry, lang)
        next_cmd = f"python -B -X utf8 scripts/hf.py undo {step_id} --apply --lang {lang}"
        if args.as_json:
            out_doc: dict[str, Any] = {
                "schema": "harness-foundry-undo/v2.7",
                "mode": "preview",
                "id": step_id,
                "state_file": entry["state_file_redacted"],
                "summary": desc,
                "next_cmd": next_cmd,
            }
            if args.show:
                out_doc["rollback"] = rb_script
            print(json.dumps(out_doc, indent=2, ensure_ascii=False))
            return EXIT_OK

        print(f"## {T['undo_preview_title']}: `{step_id}`\n")
        print(f"- **{'状态文件' if zh else 'State file'}**: `{entry['state_file_redacted']}`")
        print(f"- **{'将还原' if zh else 'Will restore'}**: {desc}")
        if args.show:
            print(f"- **{T['rollback_lbl']}**:\n```powershell\n{rb_script}\n```")
        else:
            print(f"- **{'查看完整脚本' if zh else 'Show full script'}**: `python -B -X utf8 scripts/hf.py undo {step_id} --show --lang {lang}`")
        print(f"- **{'执行回滚' if zh else 'Execute rollback'}**: `{next_cmd}`")
        return EXIT_OK

    # Mode 3: `undo <id> --apply`
    rc, stdout_txt, stderr_txt = _run_ps_script(rb_script)
    if rc != 0:
        if args.as_json:
            print(json.dumps({
                "schema": "harness-foundry-undo/v2.7",
                "mode": "apply",
                "id": step_id,
                "status": "failed",
                "ps_exit_code": rc,
                "stdout": hf_common.redact(stdout_txt),
                "stderr": hf_common.redact(stderr_txt),
            }, indent=2, ensure_ascii=False))
        else:
            print(f"## {'回滚失败或已保护中断' if zh else 'Undo Failed / Guard Stopped'}: `{step_id}` (exit={rc})\n", file=sys.stderr)
            if stderr_txt:
                print(hf_common.redact(stderr_txt), file=sys.stderr)
            if stdout_txt:
                print(hf_common.redact(stdout_txt))
        return EXIT_FAILED

    if args.as_json:
        print(json.dumps({
            "schema": "harness-foundry-undo/v2.7",
            "mode": "apply",
            "id": step_id,
            "status": "undone",
            "reopen_terminal_hint": T["reopen_hint"],
        }, indent=2, ensure_ascii=False))
        return EXIT_OK

    print(f"## {'已回滚' if zh else 'Undone'}: `{step_id}`\n")
    print(f"- {T['reopen_hint']}")
    return EXIT_OK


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
        description="Harness Foundry v2.7 — Simplified CLI: check -> fix -> undo (with diagnose/plan/verify aliases)",
    )
    sub = ap.add_subparsers(dest="command", required=True)

    # Primary verb 1: check
    p_chk = sub.add_parser("check", help="Strictly zero-write host & 7-Harness check (--live for local live verify)")
    p_chk.add_argument("--spec", type=Path, default=reconcile.DEFAULT_SPEC)
    p_chk.add_argument("--live", action="store_true", help="Run live non-mutating local verification (same as verify --backend local)")
    p_chk.add_argument("--strict", action="store_true", help="With --live: exit 2 if local verify detects drifts or failures")
    p_chk.add_argument("--lang", choices=["zh", "en"], default="zh")
    p_chk.add_argument("--json", action="store_true", dest="as_json")
    p_chk.add_argument("--out", type=Path, default=None, help="Optional path to save sanitized check JSON")
    p_chk.add_argument("--target-repo", type=Path, default=None, help="Optional path to your project repo to check AGENTS.md")
    p_chk.add_argument("--wsl-distro", default="")
    p_chk.add_argument("--allow-wsl-wakeup", action="store_true")

    # Primary verb 2: fix
    p_fix = sub.add_parser("fix", help="List pending items (<3 KB), preview one (`fix <id>`), or apply ONE item (`fix <id> --apply`)")
    p_fix.add_argument("step_id", nargs="?", default="", help="Optional single step ID to preview or apply")
    p_fix.add_argument("--apply", action="store_true", help="Execute the specified single step ID and run automatic re-check")
    p_fix.add_argument("--show", action="store_true", help="Print the full PowerShell script body during preview")
    p_fix.add_argument("--spec", type=Path, default=reconcile.DEFAULT_SPEC)
    p_fix.add_argument("--tier", choices=["all", "p0", "user", "admin", "wsl2", "harnesses"], default="all")
    p_fix.add_argument("--lang", choices=["zh", "en"], default="zh")
    p_fix.add_argument("--json", action="store_true", dest="as_json")
    p_fix.add_argument("--target-repo", type=Path, default=None, help="Optional path to your project repo to check AGENTS.md")
    p_fix.add_argument("--wsl-distro", default="")
    p_fix.add_argument("--allow-wsl-wakeup", action="store_true")

    # Primary verb 3: undo
    p_undo = sub.add_parser("undo", help="List ~/.hf-state-*.json items, preview (`undo <id>`), or roll back (`undo <id> --apply`)")
    p_undo.add_argument("step_id", nargs="?", default="", help="Optional single step ID to preview or undo")
    p_undo.add_argument("--apply", action="store_true", help="Execute rollback for the specified step ID")
    p_undo.add_argument("--show", action="store_true", help="Print the full PowerShell rollback script during preview")
    p_undo.add_argument("--lang", choices=["zh", "en"], default="zh")
    p_undo.add_argument("--json", action="store_true", dest="as_json")

    # Legacy aliases (100% unchanged parameters, JSON fields, and exit codes)
    p_diag = sub.add_parser("diagnose", help="Alias for `check` (strictly zero-write host & 7-Harness diagnosis)")
    p_diag.add_argument("--spec", type=Path, default=reconcile.DEFAULT_SPEC)
    p_diag.add_argument("--lang", choices=["zh", "en"], default="zh")
    p_diag.add_argument("--json", action="store_true", dest="as_json")
    p_diag.add_argument("--out", type=Path, default=None, help="Optional path to save sanitized diagnose JSON")
    p_diag.add_argument("--target-repo", type=Path, default=None, help="Optional path to your project repo to check AGENTS.md")
    p_diag.add_argument("--wsl-distro", default="")
    p_diag.add_argument("--allow-wsl-wakeup", action="store_true")

    p_plan = sub.add_parser("plan", help="Legacy alias: full progressive plan with scripts & rollbacks")
    p_plan.add_argument("--spec", type=Path, default=reconcile.DEFAULT_SPEC)
    p_plan.add_argument("--tier", choices=["all", "p0", "user", "admin", "wsl2", "harnesses"], default="all")
    p_plan.add_argument("--lang", choices=["zh", "en"], default="zh")
    p_plan.add_argument("--json", action="store_true", dest="as_json")
    p_plan.add_argument("--target-repo", type=Path, default=None, help="Optional path to your project repo to check AGENTS.md")
    p_plan.add_argument("--wsl-distro", default="")
    p_plan.add_argument("--allow-wsl-wakeup", action="store_true")

    p_ver = sub.add_parser("verify", help="Alias for `check --live` (verify local state non-destructively)")
    p_ver.add_argument("--spec", type=Path, default=reconcile.DEFAULT_SPEC)
    p_ver.add_argument("--backend", default="local", help="Verification backend (local only; removed backends return a clear migration error)")
    p_ver.add_argument("--strict", action="store_true", help="Exit 2 if local verify detects drifts or failures")
    p_ver.add_argument("--lang", choices=["zh", "en"], default="zh")
    p_ver.add_argument("--json", action="store_true", dest="as_json")

    args = ap.parse_args()
    if args.command == "check":
        return cmd_check(args)
    if args.command == "fix":
        return cmd_fix(args)
    if args.command == "undo":
        return cmd_undo(args)
    if args.command == "diagnose":
        return cmd_diagnose(args)
    if args.command == "plan":
        return cmd_plan(args)
    return cmd_verify(args)


if __name__ == "__main__":
    raise SystemExit(main())
