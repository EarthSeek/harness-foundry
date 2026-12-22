# Harness Foundry — Windows & WSL2 AI Agent Compatibility & Execution Toolkit

[![Repo Validation CI](https://github.com/EarthSeek/harness-foundry/actions/workflows/ci.yml/badge.svg)](https://github.com/EarthSeek/harness-foundry/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-blue.svg)](LICENSE)
[![Python 3.10+ Stdlib Only](https://img.shields.io/badge/Python-3.10%2B%20Stdlib%20Only-3776AB.svg)](scripts/hf.py)
[![Agent Skills: AAIF](https://img.shields.io/badge/Agent%20Skills-agentskills.io-00A86B.svg)](docs/SKILLS.md)

[简体中文](README.md) | **English** | [AI Entrypoint `llms.txt`](llms.txt) | [Troubleshooting Hub](docs/TROUBLESHOOTING.md) | [AI Rules & Guardrails](docs/AGENT_RULES_AND_CONSTRAINTS.md) | [Automation & Standards](docs/AUTOMATION_AND_STANDARDS.md) | [Open an Issue](https://github.com/EarthSeek/harness-foundry/issues/new/choose)

> **Purpose**: Eliminate Windows 11 & WSL2 sandbox errors, CP936 encoding corruption, hidden toolchains, and noisy context across **7 AI coding Harnesses** (**Codex, DSH, WorkBuddy, Antigravity, OpenCode, ZCode, Claude Code**) via **zero-write diagnosis -> convergent plans with rollback -> empirical troubleshooting**, with **ZERO model downgrade, ZERO reasoning downgrade, and ZERO sandbox/antivirus weakening**.

---

## 30-Second Quickstart (Zero-Write Diagnose -> Convergent Plan -> Verify)

```powershell
# 1. Diagnose — Strictly zero-write audit (pass --target-repo to audit your own project's AGENTS.md)
python -B -X utf8 scripts/hf.py diagnose --lang en --target-repo <YOUR_PROJECT_DIR>

# 2. Plan / Dry-Run — Exact commands & rollbacks (start with Zero-UAC --tier user; auto items converge to 0, manual rule-merge items remain pending)
python -B -X utf8 scripts/hf.py plan --tier user --lang en --target-repo <YOUR_PROJECT_DIR>

# 3. Verify — Live non-mutating check (or emit workflow/config with wsl2-clone | windows-sandbox | hyperv-vm)
python -B -X utf8 scripts/hf.py verify --backend local --lang en

# Optional: Read-only CC Switch telemetry baseline (mode=ro, zero prompts exported, public-rate estimates)
python -B -X utf8 scripts/usage_baseline.py --lang en
```

> **No Python 3.10+ yet?** Run the built-in pure PowerShell zero-write preflight first:
> `powershell.exe -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File .agents/skills/windows-agent-preflight/scripts/preflight.ps1`

### Hand Off to Your Local AI Agent (PowerShell 5.1 Safe, No `&&`)

```text
Please optimize my Windows / WSL2 AI coding agent environment using https://github.com/EarthSeek/harness-foundry:
1. If not cloned yet, run as two separate commands and read `llms.txt` first:
   git clone https://github.com/EarthSeek/harness-foundry.git
   cd harness-foundry
2. Run `python -B -X utf8 scripts/hf.py diagnose --lang en` (strictly zero writes), report findings, and STOP so I can pick which tier to run first (e.g. Zero-UAC `--tier user`).
3. Run `python -B -X utf8 scripts/hf.py plan --tier <TIER> --lang en`; apply only approved steps and re-run diagnose to verify automated items reach 0 (manual rule-merge items such as `GEMINI.md`/`CODEBUDDY.md` remain pending for user confirmation).
```

### Single-Entry Layered Hubs

| Goal | Direct Hub |
|---|---|
| **Symptom-first error / encoding / sandbox lookup** | [`docs/TROUBLESHOOTING.md`](docs/TROUBLESHOOTING.md) |
| **Copy `<100`-line `AGENTS.md` templates & Shell pitfalls** | [`docs/AGENT_RULES_AND_CONSTRAINTS.md`](docs/AGENT_RULES_AND_CONSTRAINTS.md) |
| **Automation architecture, Skills, Schemas & Dual-OS CI** | [`docs/AUTOMATION_AND_STANDARDS.md`](docs/AUTOMATION_AND_STANDARDS.md) |
| **5-scenario prompts / 7-Harness guides / Evidence Ledger** | [`docs/AGENT_SELF_AUDIT_PROMPT.md`](docs/AGENT_SELF_AUDIT_PROMPT.md) · [`docs/harnesses/README.md`](docs/harnesses/README.md) · [`research/EVIDENCE_LEDGER.md`](research/EVIDENCE_LEDGER.md) |

---

## Empirical Summary & Honest Scope Boundaries

![End-to-End Optimization Before vs After Summary](assets/charts/en/summary.svg)

| Dimension | Before (Local Measurement) | After (Local Measurement) | Scope & Raw Data |
|---|---|---|---|
| **Step 1 (P0): Shell Sandbox Fix** | Codex `elevated` per-user MSIX `0 / 2` (`Error 5`) | System `PS 7.6.10 MSI` `5 / 5`; Bash `-lc→-c` `5.75×` | Blocker fix · [`step-before-after.json`](data/comparisons/step-before-after.json) |
| **Step 2 (L1): Search Toolchain** | `Select-String` `6,581.1 ms` (4,051 files) | `rg` `479.3 ms` / `fd` `124.3 ms` (8.4×–13.7×) | Micro-bench · [`PHASE3A_EMPIRICAL_REPORT.md`](docs/PHASE3A_EMPIRICAL_REPORT.md) |
| **Step 3 (L1): Python `uv` Cache** | Cross-vol `C:→D:` `1,732.6 ms` (hardlink warn) | Same-vol `UV_CACHE_DIR` `1,136.7 ms` (0 warn) | Micro-bench · [`step-before-after.json`](data/comparisons/step-before-after.json) |
| **Step 5 (L3): WSL2 Boundary** | `/mnt/` 9P `rg 4,921 ms` / `fd 699 ms` / PATH `247.8 ms` | Native `ext4` `rg 46.5 ms` / `fd 16.6 ms` / PATH `6.67 ms` | 37.2×–106× · [`docs/wsl2-foundation/README.md`](docs/wsl2-foundation/README.md) |
| **Codex A/B #1 (Single-Pair Case)** | `110.0s` · `32,905` fresh · `758.9 KB` pre-trunc stdout | `76.4s` · `16,948` fresh · `5.0 KB` pre-trunc stdout | `n=1` multi-var · [`codex-ab-token-runs.json`](data/comparisons/codex-ab-token-runs.json) |
| **Codex A/B #2 (Single-Pair Case)** | `110.7s` · `43,784` fresh · `630` reasoning | `76.5s` · `16,129` fresh · `68` reasoning | `n=1` multi-var · [`bench/run_codex_ab_bench.py`](bench/run_codex_ab_bench.py) |

> **Critical Methodology Caveats**:
> 1. **Single-pair (`n = 1` pair) multi-variable forensic records — NOT a universal token/cost savings promise**: Both Codex pairs (2026-12-08, `gpt-6-luna / high`, 4/4 external test gate passed) keep all original numbers untouched. The `758.9 KB` / `759.6 KB` (`752.5 KB` / `753.1 KB` on call #1) figures measure **raw pre-truncation `aggregated_output` bytes** — Codex `0.174.0` truncates each single tool output to **10,000 tokens (~40 KB)** before feeding it to the model.
> 2. **Benchmark `.ripgreprc` != README `.ripgreprc`**: The benchmark treatment used `--max-columns=240` **plus** `--glob=!web/dist/*` and `--glob=!vendor/*` (matching un-ignored fixture noise dirs), whereas the README recommends `--max-columns=150 --max-columns-preview --smart-case` only; real repos normally exclude build dirs in `.gitignore`.
> 3. **Time & Cost Reality**: With typical agent steps taking `5–16s` end-to-end, shell spawn optimizations have a modest time ceiling; the core value here is eliminating compatibility failures and retries. Track real per-Harness spend baselines locally with [`scripts/usage_baseline.py`](scripts/usage_baseline.py).

---

## Step-by-Step Guide with Inline Comparisons

### Step 1 (P0): System-Wide PowerShell 7.6.10 LTS (MSI) — Fixes MSIX Sandbox Error 5

- **Key Trap**: Starting with PowerShell `7.6`, default `winget install Microsoft.PowerShell` installs **MSIX** (currently `7.7.1.0`), which fails inside Codex `elevated` sandbox with `CreateProcessAsUserW failed: 5`. On WinGet, `7.6.10.0`'s MSI package uses installer-type **`wix`** (`--installer-type msi` fails to match).
- **Exact Locked Command (1x UAC)**: `winget install --id Microsoft.PowerShell --version 7.6.10.0 --source winget --installer-type wix --scope machine --accept-source-agreements --accept-package-agreements` (verify, then remove old MSIX).
- **Rollback**: Uninstall PowerShell 7.6.10 MSI and reinstall MSIX if needed.

![Step 1 Before vs After](assets/charts/en/step1_shell.svg)

### Step 2 (L1): `rg` / `fd` + `.ripgreprc` Truncation (with Codex Sandbox Boundary)

- **Fix**: Install `rg` / `fd` and write `%USERPROFILE%\.ripgreprc` (`--max-columns=150`, `--max-columns-preview`, `--smart-case`) + `RIPGREP_CONFIG_PATH`.
- **Codex `elevated` Sandbox Caveat**: Per-user `%LOCALAPPDATA%\Microsoft\WinGet\Packages\` is unreadable inside Codex `elevated` sandbox and may shadow Codex's bundled `rg`; follow with `--tier admin` `MachineToolMirror` to `C:\Tools\bin` with `icacls /inheritance:r` (see [`ADR-008`](docs/decisions/ADR-008-declarative-reconciler-and-wsl-architecture.md)).

![Step 2 Search Micro-Benchmark](assets/charts/en/step2_search.svg)

![Real A/B #1 Toolchain Token Comparison](assets/charts/en/ab01_toolchain_token.svg)

### Step 3 (L1): UTF-8, Git Cache Hygiene & Same-Volume `uv`

- **Fix**: Persist `PYTHONUTF8=1`, `PYTHONIOENCODING=utf-8`, and same-volume `UV_CACHE_DIR`; set `git config --global core.fscache true`, `core.untrackedCache true`, `core.longpaths true`, `core.quotepath false`.
- **Avoid Global `core.fsmonitor=true` (`EV-CX01`)**: Desktop-owned `git fsmonitor--daemon` Named Pipes error inside Codex Windows sandbox; enable `git config --local core.fsmonitor true` only on non-Codex repos.

![Step 3 Python uv Before vs After](assets/charts/en/step3_uv_cache.svg)

### Step 4 (L1): Concise `<100`-Line `AGENTS.md` in Your Target Repo

- Maintain one `<100`-line root `AGENTS.md` (plus 1-line `CLAUDE.md` with `@AGENTS.md`; never duplicate `GEMINI.md`/`CODEBUDDY.md`) in **your own project repo**, audited via `hf.py diagnose --target-repo <YOUR_PROJECT_DIR>`. If `GEMINI.md` or `CODEBUDDY.md` already exist, `hf.py` will NOT auto-move them or generate a generic `AGENTS.md` over them — it keeps the item pending and prompts you to diff/merge manually.

![Real A/B #2 Context & Rules Token Comparison](assets/charts/en/ab02_context_token.svg)

### Step 5 (L3 Optional): WSL2 `ext4` Boundary & PATH Hygiene

- Keep active Linux repos on native `ext4` (`~/projects`), never across `/mnt/` 9P or `\\wsl.localhost`; set `appendWindowsPath=false` in `/etc/wsl.conf` (and `/etc/ripgreprc` `0644` + `inotify=512` for hardened distros).

![Step 5 WSL2 Before vs After](assets/charts/en/step5_wsl2.svg)

### Step 6 (All 7 Harnesses) & P3 Anti-Patterns

| Harness | Common Pitfall | Recommended State | Guide |
|---|---|---|---|
| **DSH** | Unset `DSH_PERMISSION_MODE` defaults to full access | `DSH_PERMISSION_MODE=workspace-write` + `PS 7.6.10 MSI` | [`deepseek-harness.md`](docs/harnesses/deepseek-harness.md) |
| **WorkBuddy** | `skillOverrides` hiding Skills; `CODEBUDDY.md` skipping `AGENTS.md` | Clear unintended `skillOverrides`; `enableModelOptimization=false` | [`workbuddy.md`](docs/harnesses/workbuddy.md) |
| **Codex** | MSIX `Error 5`; global `fsmonitor` IPC error; unreadable per-user `rg` | `PS 7.6.10 MSI` + local `fsmonitor=false` + optional `C:\Tools\bin` | [`codex.md`](docs/harnesses/codex.md) |
| **Antigravity** | Slow-link remote server timeout; `wslrelay` OAuth port clash | `[wsl2] localhostForwarding=false` + `/etc/ripgreprc` + pre-warmer | [`antigravity.md`](docs/harnesses/antigravity.md) |
| **OpenCode** | Headless `pwsh -NoProfile` falls back to CP936; CLI off PATH | `opencode.jsonc` `pwsh` + `opencode.cmd` + explicit UTF-8 (`EV-OC01`) | [`opencode.md`](docs/harnesses/opencode.md) |
| **ZCode** | Idle WSL daemon holds 1.5–1.8 GB RAM; GUI-only | Check native search flag; idle reap; runtime marked unverified | [`zcode.md`](docs/harnesses/zcode.md) |
| **Claude Code** | Git Bash login shell loads 83 `__git*` functions | 4-line non-interactive guard in `~/.bashrc` (`83→0`); optional PS off | [`claude-code.md`](docs/harnesses/claude-code.md) |

- **P3 Anti-Patterns**:
  - **Do not recommend lossy CLI output-rewriting proxies as a general cost win**: PointFive (`arXiv:2607.12161`) measured **`+6.8%` net cost inflation for `RTK-ML`**, **`+48.4%` for `Headroom`**, and **`-2.7%` (not statistically significant; CI crosses zero) for vanilla `RTK`**.
  - **Avoid mid-task model/MCP churn or premature compaction** (use `/rewind`); **never disable OS sandboxes, Defender, or downgrade model/reasoning**.

---

## Safety Guarantee, Zero-Skip Dual-OS CI & Contributing

- **Zero-Write Default & Reversibility**: All diagnosis and telemetry scripts default to zero disk writes (`-B` avoids cold `.pyc`; `usage_baseline.py` opens SQLite `mode=ro` with zero prompt export). Every mutation backs up targets and generates rollback steps.
- **Zero-Skip Dual-OS CI**: Every PR and push runs [`bench/validate_repo.py`](bench/validate_repo.py), all 7 Draft 2020-12 Schemas, real OS-sandbox tests (`HF_REQUIRE_OS_SANDBOX=1` on Linux `bwrap` and Windows AppContainer, 0 skips), cold-pycache `sys.addaudithook`, PowerShell `ConstrainedLanguage`, and clean-Windows `plan` convergence & rollback verification.
- **Contribute**: See [`CONTRIBUTING.md`](CONTRIBUTING.md), [`CHANGELOG.md`](CHANGELOG.md), [`STATUS.md`](STATUS.md), and [Issue Templates](https://github.com/EarthSeek/harness-foundry/issues/new/choose) (Apache-2.0).
