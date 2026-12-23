# Harness Foundry — Detailed Optimization Guide, Empirical Summary & 7-Harness Matrix

[简体中文](OPTIMIZATION_GUIDE.md) | **English** | [Back to README](../README.en.md) | [Troubleshooting Hub](TROUBLESHOOTING.md) | [AI Rules & Guardrails](AGENT_RULES_AND_CONSTRAINTS.md) | [Automation & Standards](AUTOMATION_AND_STANDARDS.md)

> This document holds the complete empirical summary, methodology caveats, step-by-step details, Step 5 WSL2 chart, 7-Harness matrix, and P3 anti-patterns moved out of the slimmed [`README.en.md`](../README.en.md), with all original numbers and qualifiers preserved verbatim.

---

## 1. Empirical Summary & Honest Scope Boundaries

| Dimension | Before (Local Measurement) | After (Local Measurement) | Scope & Raw Data |
|---|---|---|---|
| **Step 1 (P0): Shell Sandbox Fix** | Codex `elevated` per-user MSIX `0 / 2` (`Error 5`) | System `PS 7.6.10 MSI` `5 / 5`; Bash `-lc→-c` `5.75×` | Blocker fix · [`step-before-after.json`](../data/comparisons/step-before-after.json) |
| **Step 2 (L1): Search Toolchain** | `Select-String` `6,581.1 ms` (4,051 files) | `rg` `479.3 ms` / `fd` `124.3 ms` (8.4×–13.7×) | Micro-bench · [`PHASE3A_EMPIRICAL_REPORT.md`](PHASE3A_EMPIRICAL_REPORT.md) |
| **Step 3 (L1): Python `uv` Cache** | Cross-vol `C:→D:` `1,732.6 ms` (hardlink warn) | Same-vol `UV_CACHE_DIR` `1,136.7 ms` (0 warn) | Micro-bench · [`step-before-after.json`](../data/comparisons/step-before-after.json) |
| **Step 5 (L3): WSL2 Boundary** | `/mnt/` 9P `rg 4,921 ms` / `fd 699 ms` / PATH `247.8 ms` | Native `ext4` `rg 46.5 ms` / `fd 16.6 ms` / PATH `6.67 ms` | 37.2×–106× · [`docs/wsl2-foundation/README.md`](wsl2-foundation/README.md) |
| **Codex A/B #1 (Single-Pair Case)** | `110.0s` · `32,905` fresh · `758.9 KB` pre-trunc stdout | `76.4s` · `16,948` fresh · `5.0 KB` pre-trunc stdout | `n=1` multi-var · [`codex-ab-token-runs.json`](../data/comparisons/codex-ab-token-runs.json) |
| **Codex A/B #2 (Single-Pair Case)** | `110.7s` · `43,784` fresh · `630` reasoning | `76.5s` · `16,129` fresh · `68` reasoning | `n=1` multi-var · [`bench/run_codex_ab_bench.py`](../bench/run_codex_ab_bench.py) |

> **Critical Methodology Caveats**:
> 1. **Single-pair (`n = 1` pair) multi-variable forensic records — NOT a universal token/cost savings promise**: Both Codex pairs (2026-12-08, `gpt-6-luna / high`, 4/4 external test gate passed) keep all original numbers untouched. The `758.9 KB` / `759.6 KB` (`752.5 KB` / `753.1 KB` on call #1) figures measure **raw pre-truncation `aggregated_output` bytes** — Codex `0.174.0` truncates each single tool output to **10,000 tokens (~40 KB)** before feeding it to the model.
> 2. **Benchmark `.ripgreprc` != README `.ripgreprc`**: The benchmark treatment used `--max-columns=240` **plus** `--glob=!web/dist/*` and `--glob=!vendor/*` (matching un-ignored fixture noise dirs), whereas the README recommends `--max-columns=150 --max-columns-preview --smart-case` only; real repos normally exclude build dirs in `.gitignore`.
> 3. **Time & Cost Reality**: With typical agent steps taking `5–16s` end-to-end, shell spawn optimizations have a modest time ceiling; the core value here is eliminating compatibility failures and retries. Track real per-Harness spend baselines locally with [`scripts/usage_baseline.py`](../scripts/usage_baseline.py).

---

## 2. Step-by-Step Guide & Comparison Visuals

### Step 1 (P0): System-Wide PowerShell 7.6.10 LTS (MSI) — Fixes MSIX Sandbox Error 5

- **Key Trap**: Starting with PowerShell `7.6`, default `winget install Microsoft.PowerShell` installs **MSIX** (currently `7.7.1.0`), which fails inside Codex `elevated` sandbox with `CreateProcessAsUserW failed: 5`. On WinGet, `7.6.10.0`'s MSI package uses installer-type **`wix`** (`--installer-type msi` fails to match).
- **Exact Locked Command (1x UAC)**: `winget install --id Microsoft.PowerShell --version 7.6.10.0 --source winget --installer-type wix --scope machine --accept-source-agreements --accept-package-agreements` (verify, then remove old MSIX).
- **Rollback**: Uninstall PowerShell 7.6.10 MSI and reinstall MSIX if needed.

![Step 1 Before vs After](../assets/charts/en/step1_shell.svg)

### Step 2 (L1): `rg` / `fd` + `.ripgreprc` Truncation (with Codex Sandbox Boundary)

- **Fix**: Install `rg` / `fd` and write `%USERPROFILE%\.ripgreprc` (`--max-columns=150`, `--max-columns-preview`, `--smart-case`) + `RIPGREP_CONFIG_PATH`.
- **Codex `elevated` Sandbox Caveat (Opt-In Only, NOT a Default Step)**: Per-user `%LOCALAPPDATA%\Microsoft\WinGet\Packages\` is unreadable inside Codex `elevated` sandbox and may shadow Codex's bundled `rg`; **enable `--tier admin` `MachineToolMirror` to `C:\Tools\bin` with `icacls /inheritance:r` only when Codex sandbox cannot read tools** (see [`ADR-008`](decisions/ADR-008-declarative-reconciler-and-wsl-architecture.md) and [`ADR-011`](decisions/ADR-011-batch-b1-repository-pruning-and-extras-split.md)).

### Step 3 (L1): UTF-8, Git Cache Hygiene & Same-Volume `uv`

- **Fix**: Persist `PYTHONUTF8=1`, `PYTHONIOENCODING=utf-8`, and same-volume `UV_CACHE_DIR`; set `git config --global core.fscache true`, `core.untrackedCache true`, `core.longpaths true`, `core.quotepath false`.
- **Avoid Global `core.fsmonitor=true` (`EV-CX01`)**: Desktop-owned `git fsmonitor--daemon` Named Pipes error inside Codex Windows sandbox; enable `git config --local core.fsmonitor true` only on non-Codex repos.

### Step 4 (L1): Concise `<100`-Line `AGENTS.md` in Your Target Repo

- Maintain one `<100`-line root `AGENTS.md` (plus 1-line `CLAUDE.md` with `@AGENTS.md`; never duplicate `GEMINI.md`/`CODEBUDDY.md`) in **your own project repo**, audited via `hf.py check --target-repo <YOUR_PROJECT_DIR>`. If `GEMINI.md` or `CODEBUDDY.md` already exist, `hf.py` will NOT auto-move them or generate a generic `AGENTS.md` over them — `fix --apply` refuses and prompts you to diff/merge manually.

### Step 5 (L3 Optional): WSL2 `ext4` Boundary & PATH Hygiene

- Keep active Linux repos on native `ext4` (`~/projects`), never across `/mnt/` 9P or `\\wsl.localhost`; set `appendWindowsPath=false` in `/etc/wsl.conf` (and `/etc/ripgreprc` `0644` + `inotify=512` for hardened distros).

![Step 5 WSL2 Before vs After](../assets/charts/en/step5_wsl2.svg)

---

## 3. Step 6 (All 7 Harnesses) & P3 Anti-Patterns

| Harness | Common Pitfall | Recommended State | Guide |
|---|---|---|---|
| **DSH** | Unset `DSH_PERMISSION_MODE` defaults to full access | `DSH_PERMISSION_MODE=workspace-write` + `PS 7.6.10 MSI` | [`deepseek-harness.md`](harnesses/deepseek-harness.md) |
| **WorkBuddy** | `skillOverrides` hiding Skills; `CODEBUDDY.md` skipping `AGENTS.md` | Clear unintended `skillOverrides`; `enableModelOptimization=false` | [`workbuddy.md`](harnesses/workbuddy.md) |
| **Codex** | MSIX `Error 5`; global `fsmonitor` IPC error; unreadable per-user `rg` | `PS 7.6.10 MSI` + local `fsmonitor=false` + optional `C:\Tools\bin` | [`codex.md`](harnesses/codex.md) |
| **Antigravity** | Slow-link remote server timeout; `wslrelay` OAuth port clash | `[wsl2] localhostForwarding=false` + `/etc/ripgreprc` + pre-warmer | [`antigravity.md`](harnesses/antigravity.md) |
| **OpenCode** | Headless `pwsh -NoProfile` falls back to CP936; CLI off PATH | `opencode.jsonc` `pwsh` + `opencode.cmd` + explicit UTF-8 (`EV-OC01`) | [`opencode.md`](harnesses/opencode.md) |
| **ZCode** | Idle WSL daemon holds 1.5–1.8 GB RAM; GUI-only | Check native search flag; idle reap; runtime marked unverified | [`zcode.md`](harnesses/zcode.md) |
| **Claude Code** | Git Bash login shell loads 83 `__git*` functions | 4-line non-interactive guard in `~/.bashrc` (`83→0`); optional PS off | [`claude-code.md`](harnesses/claude-code.md) |

- **P3 Anti-Patterns**:
  - **Do not recommend lossy CLI output-rewriting proxies as a general cost win**: PointFive (`arXiv:2607.12161`) measured **`+6.8%` net cost inflation for `RTK-ML`**, **`+48.4%` for `Headroom`**, and **`-2.7%` (not statistically significant; CI crosses zero) for vanilla `RTK`**.
  - **Avoid mid-task model/MCP churn or premature compaction** (use `/rewind`); **never disable OS sandboxes, Defender, or downgrade model/reasoning**.
