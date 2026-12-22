---
name: windows-agent-preflight
description: >-
  Run a zero-write, zero-credential-leak passive preflight audit on a Windows 11
  workstation before optimizing or troubleshooting AI coding agents (Codex,
  Antigravity, Claude Code, DeepSeek Harness, OpenCode, ZCode, WorkBuddy). Use when a user
  asks to audit, diagnose, or optimize their Windows AI agent execution environment
  (PowerShell version/MSIX ACL, UTF-8 encoding, rg/fd/uv/Git settings, bash PATH
  order, CC Switch traps, or OS sandbox eligibility).
license: MIT
compatibility: Windows 10/11 with Windows PowerShell 5.1 or PowerShell 7+. Read-only; requires no admin privileges and no network access.
metadata:
  author: EarthSeek
  version: "1.1"
---

# Windows AI Agent Preflight Audit

Perform a fast, strictly passive diagnostic of a Windows AI agent workstation and produce an evidence-backed upgrade checklist without leaking credentials, launching background services, or weakening security boundaries.

## Hard Safety Rules (Non-Negotiable)

1. **Zero writes during preflight**: Do not modify environment variables, registry, Git config, profiles, or Harness configs until the user reviews the gap report and explicitly approves changes.
2. **Zero side effects / zero service launch**: Do **not** auto-launch interactive AI agent CLIs, local web servers (e.g., `dsh web`), or dot-source user PowerShell profiles during passive preflight. For WSL metadata during *passive Windows-only preflight*, read the `Lxss` registry or use `wsl -l --running -q` (never cold-start stopped distros with `wsl --status` or `wsl -l -v`; `wsl -l -v` is only allowed when explicitly performing an active WSL task).
3. **Zero credential leakage**: Never run `git config --global --list` and never print raw `HTTP_PROXY`/`HTTPS_PROXY`/`ALL_PROXY` values or API tokens. Query only whitelisted keys and redact `%USERPROFILE%`.
4. **Never compromise quality or security**: Never recommend downgrading model tier/reasoning effort, disabling Defender (`/disallowAv`), enabling Turbo/full-access bypasses, or installing lossy CLI output compression proxies (RTK/Headroom/Caveman).

## Workflow

### Step 1: Run the Passive Preflight Script

Run the self-contained PowerShell preflight script bundled inside this Skill directory (works from **any** working directory and inside Codex `ConstrainedLanguage` sandbox; add `-Format kv` for line-oriented `k=v` output):

```powershell
powershell.exe -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "<skill-dir>/scripts/preflight.ps1"
```

Replace `<skill-dir>` with the directory containing this `SKILL.md`. The script inspects **both** the active Harness process `PATH` (preserving shims such as `.desktop-bin` or bundled runtimes) and the persisted `Machine + User` registry `PATH` without overwriting host `PATH` first.

> Optional (only when `cwd` is the `harness-foundry` repository root and `Test-Path scripts/audit.py` is true): you may also run `python -X utf8 scripts/audit.py --phase baseline --lang zh` for repository-level Before/After visual reporting. Do not invoke `scripts/audit.py` from outside that repository.

### Step 2: Interpret Findings Against Verified Rules

Evaluate the script output using these empirically verified checks:

1. **OS Sandbox Eligibility**:
   - Codex MXC requires Win11 24H2 `26100.9278+` or 25H2 `26200.9278+`. Below that build, **never** set `windows.sandbox = "mxc"` (keep `elevated`).
   - Antigravity AppContainer requires Win11 24H2 `2026-08+` updates.
2. **PowerShell Edition & Packaging ACL**:
   - `<7.6.10` is affected by `CVE-2026-121675`.
   - On Win11 `<26100.9278` with Codex `elevated` sandbox, per-user MSIX `pwsh` (`WindowsApps\pwsh.exe`) fails with `CreateProcessAsUserW failed: 5 (Access Denied)`. Recommend **PowerShell `7.6.10` LTS (MSI)** at `C:\Program Files\PowerShell\7\pwsh.exe` (standard `BUILTIN\Users` RX ACL + DSH primary path), installed **before** removing old MSIX. (If keeping `7.7.0`, require MXC or a self-contained ZIP in a standard multi-user readable directory—never claim 7.6 starts faster than 7.7.)
   - **Codex Elevated Sandbox `rg`/`fd` & `.ripgreprc` ACL Trap**: Per-user WinGet packages under `%LOCALAPPDATA%\Microsoft\WinGet\Packages\` and `%USERPROFILE%\.ripgreprc` are unreadable to `CodexSandboxUsers`, causing sandboxed `rg` to fail and fall back to unbounded `git grep` (empirically verified: +752 KB noise & +94% fresh input tokens). For Codex elevated sandbox users, place `rg`/`fd` and `ripgreprc` in a sandbox-readable machine path (e.g. `C:\Tools\bin` and `C:\ProgramData\ripgrep\ripgreprc`).
3. **Search & Packaging CLI**:
   - Missing `rg` or `fd` → L1 mandatory install (`winget install BurntSushi.ripgrep.MSVC sharkdp.fd`) plus `%USERPROFILE%\.ripgreprc` (`--max-columns=150`, `--max-columns-preview`, `--smart-case`) and User `RIPGREP_CONFIG_PATH`.
   - Multi-drive `uv` trap: if active repos live on `D:` (or another non-`C:` NTFS volume) while `uv cache dir` is on `C:`, cross-volume hardlinks fall back to full copy with warnings. Recommend setting User `UV_CACHE_DIR` on the primary workspace NTFS volume.
4. **Encoding & Git Hygiene**:
   - `PYTHONUTF8=1` and `PYTHONIOENCODING=utf-8` (User scope) prevent CP936/GBK UTF-8 corruption.
   - Git global whitelist: enable `core.untrackedCache=true`, `core.fscache=true`, `core.longpaths=true`, and `core.quotepath=false` (prevents octal-escaped Chinese filenames). **Do NOT enable `core.fsmonitor=true` globally by default** (`EV-CX01`: desktop `fsmonitor--daemon` Named Pipe errors inside Codex Windows sandbox; opt in repo-local on non-Codex repos only).
   - `ExecutionPolicy`: only set `CurrentUser RemoteSigned` if local `.ps1` scripts are blocked.
5. **Bash & Harness Traps**:
   - If `where.exe bash` puts `C:\Windows\System32\bash.exe` first, record whether Git Bash exists elsewhere (e.g., `D:\Git\bin\bash.exe`); for Claude Code, prefer setting `CLAUDE_CODE_GIT_BASH_PATH` + `CLAUDE_CODE_USE_POWERSHELL_TOOL=0` and a 4-line non-interactive `~/.bashrc` guard over mutating system PATH blindly.
   - If CC Switch reports `sessionAutoSyncEnabled = True`, flag as L1 fix (known ~90% single-core CPU spin bug). If `claudeConfigDir` references `\\wsl.localhost`, flag to relocate locally.
   - Never mount `\\wsl.localhost\...` inside Windows native sandbox sessions.

### Step 3: Output a Minimal Action Plan

Present results in three concise sections:
1. **Already Healthy (Skip)** — items that already pass (do not touch them).
2. **Recommended L1 Fixes (High ROI, Reversible)** — only items actually failing/missing on this machine, with pre-change backup and exact rollback steps.
3. **Conditional L2 / Deferred Items** — OS updates, `uv` same-volume cache, WSL2 foundation, or Harness-specific checks that require user sign-off.
