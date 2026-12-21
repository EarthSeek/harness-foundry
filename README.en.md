# Harness Foundry — Windows & WSL2 AI Agent Execution Optimization

[![Repo Validation CI](https://github.com/EarthSeek/harness-foundry/actions/workflows/ci.yml/badge.svg)](https://github.com/EarthSeek/harness-foundry/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-blue.svg)](LICENSE)
[![Python 3.10+ Stdlib Only](https://img.shields.io/badge/Python-3.10%2B%20Stdlib%20Only-3776AB.svg)](scripts/audit.py)
[![Agent Skills: AAIF](https://img.shields.io/badge/Agent%20Skills-agentskills.io-00A86B.svg)](docs/SKILLS.md)

[简体中文](README.md) | **English** | [AI Entrypoint `llms.txt`](llms.txt) | [Troubleshooting Hub](docs/TROUBLESHOOTING.md) | [AI Rules & Guardrails](docs/AGENT_RULES_AND_CONSTRAINTS.md) | [Automation & Standards](docs/AUTOMATION_AND_STANDARDS.md) | [Open an Issue](https://github.com/EarthSeek/harness-foundry/issues/new/choose)

> **Make AI coding agents on Windows 11 & WSL2 faster, leaner on real Tokens, and free of sandbox errors — with ZERO model downgrade, ZERO reasoning downgrade, and ZERO sandbox/antivirus weakening.**
>
> Covers all 7 major Harnesses with equal depth: **OpenAI Codex, DeepSeek Harness (DSH), Tencent WorkBuddy, Google Antigravity, OpenCode, Zhipu ZCode, and Anthropic Claude Code**. Every chart and table in this repo is a strict **Before vs After** controlled comparison — no unrelated historical vanity metrics, no bloated frontend dashboard.

---

## 30-Second Quickstart: 3-Stage Product Surface (`Diagnose -> Plan -> Sandbox Verify`)

Skip 1,000-line tutorials — both humans and lightweight AI agents follow one deterministic **3-stage loop** that keeps full progressive control in the user's hands:

```powershell
# 1. Diagnose — Strictly zero-write, zero-wakeup audit + sandbox-backend capability detection
python -B -X utf8 scripts/hf.py diagnose --lang en

# 2. Plan / Dry-Run — Progressive tier-scoped commands & rollbacks (zero writes; start with zero-UAC --tier user)
python -B -X utf8 scripts/hf.py plan --tier user --lang en

# 3. Sandbox Verify — Pluggable backend: local | wsl2-clone | windows-sandbox | hyperv-vm
python -B -X utf8 scripts/hf.py verify --backend auto --lang en
```

> **No Python 3.10+ yet?** Run our built-in pure PowerShell zero-write preflight first:
> `powershell.exe -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File .agents/skills/windows-agent-preflight/scripts/preflight.ps1`

### 4 Pluggable `Sandbox Verify` Backends (`scripts/hf.py verify --backend ...`)

| Backend | Best For | What It Does (Zero writes by default; pass `--emit-dir` to write artifacts) |
|---|---|---|
| **`local`** | Any Windows / Linux machine (zero prereqs) | Live `reconcile --mode verify` (negative write-refusal, `WRITE_DAC`, AppContainer detection, 11 core tools) |
| **`wsl2-clone`** | Testing WSL2 changes safely | Non-destructive, zero-wakeup `wsl --export / --import` ephemeral clone workflow (never touches primary distro) |
| **`windows-sandbox`** | Windows Pro / Enterprise | Renders a read-only repo-mapped, network-disabled `.wsb` disposable Windows desktop config |
| **`hyperv-vm`** | **Full bare-metal / universal Windows Home solution** | Inspects your exact `CurrentBuild.UBR` & `C:\Windows\servicing\Packages`: on **Windows 10/11 Home**, dynamically generates a **CRLF, zero-`if(...)`-trap, `/NoRestart`, WSL2-preserving** one-time DISM `.bat` installer + reversible rollback + RAM-aware Fixed-RAM & Enhanced Session guide |

### Hand Off Directly to Your Local AI Agent (PS 5.1 & Lightweight-Agent Safe)

Paste the short prompt below to any AI coding agent (more focused workflows live in the [5-Scenario Prompt Library](docs/AGENT_SELF_AUDIT_PROMPT.md) and [4 Cross-Harness Skills](docs/SKILLS.md)):

```text
Please optimize my Windows / WSL2 AI coding agent environment progressively using https://github.com/EarthSeek/harness-foundry:
1. If the repo is not yet on disk, run these as two separate commands (for PowerShell 5.1 compatibility, do NOT use &&):
   git clone https://github.com/EarthSeek/harness-foundry.git
   cd harness-foundry
   Then read `llms.txt` first.
2. Run read-only `python -B -X utf8 scripts/hf.py diagnose --lang en` (zero writes), report current status, progressive tiers, and available sandbox verify backends, then STOP and let me pick which tier to start with (e.g. zero-UAC `--tier user`) and whether to sandbox-verify first.
3. Run `python -B -X utf8 scripts/hf.py plan --tier <TIER> --lang en` to show exact commands and rollbacks; after I approve, apply one step at a time and verify immediately via `scripts/audit.py --phase step` or `scripts/hf.py verify`.
```

> The underlying engines (`scripts/audit.py --phase baseline/step/summary` for live Before/After SVGs, `scripts/reconcile.py`, and `scripts/sentinel.py`) remain 100% directly usable and unchanged.

### Single-Entry Layered Routing (Jump Straight to What You Need)

| Goal | Direct Hub |
|---|---|
| **Look up an exact error / encoding / sandbox symptom** | [`docs/TROUBLESHOOTING.md`](docs/TROUBLESHOOTING.md) (Symptom -> Root Cause -> Fix -> Rollback) |
| **Copy `<100`-line AI rules & high-frequency Shell guardrails** | [`docs/AGENT_RULES_AND_CONSTRAINTS.md`](docs/AGENT_RULES_AND_CONSTRAINTS.md) (`AGENTS.md` templates, Shell pitfalls, P3 anti-patterns) |
| **Automation architecture, Skills & CI standards** | [`docs/AUTOMATION_AND_STANDARDS.md`](docs/AUTOMATION_AND_STANDARDS.md) (`hf.py`, declarative spec, 4 AAIF Skills, zero-skip Dual-OS CI) |
| **5-scenario prompts & 7-Harness deep guides** | [`docs/AGENT_SELF_AUDIT_PROMPT.md`](docs/AGENT_SELF_AUDIT_PROMPT.md) · [`docs/harnesses/README.md`](docs/harnesses/README.md) · [`docs/SKILLS.md`](docs/SKILLS.md) |

---

## Executive Summary (Before vs After at a Glance)

![End-to-End Optimization Before vs After Summary](assets/charts/en/summary.svg)

| Optimization Step | Before | After | Measured Impact | Reproducible Data / Script |
|---|---|---|---|---|
| **Step 1 (P0): Shell Sandbox Fix** | Codex `elevated` MSIX `0 / 2` (`Error 5`) | System-wide `PS 7.6.10 MSI` `5 / 5`; Bash `-lc→-c` `5.75×` | **0 sandbox errors** | [`step-before-after.json`](data/comparisons/step-before-after.json) |
| **Step 2 (L1): Search Toolchain** | `Select-String` `6,581.1 ms` (4,051 files) | `rg` `479.3 ms` / `fd` `124.3 ms` | **8.4× – 13.7× faster** | [`PHASE3A_EMPIRICAL_REPORT.md`](docs/PHASE3A_EMPIRICAL_REPORT.md) |
| **Step 3 (L1/L2): Python uv Cache** | Cross-vol `C:→D:` `1,732.6 ms` (hardlink warn) | Same-vol `UV_CACHE_DIR` `1,136.7 ms` (Flask warm sync `37 ms`) | **1.52× · 0 warnings** | [`step-before-after.json`](data/comparisons/step-before-after.json) |
| **Step 5 (L3): WSL2 Boundary & PATH** | `/mnt/` 9P `rg 4,921 ms` / `fd 699 ms` / PATH `247.8 ms` | Native `ext4` `rg 46.5 ms` / `fd 16.6 ms` / PATH `6.67 ms` | **37.2× – 106× faster** | [`docs/wsl2-foundation/README.md`](docs/wsl2-foundation/README.md) |
| **Real A/B #1 (Sandbox-Readable Stack)** | `110.0s` · `32,905` fresh tok · `758.9 KB` stdout | **`76.4s` · `16,948` fresh tok · `5.0 KB` stdout** | **-30.6% time · -48.5% fresh tok** | [`bench/run_codex_ab_bench.py`](bench/run_codex_ab_bench.py) |
| **Real A/B #2 (Anti-Poisoning + `.ripgreprc`)** | `110.7s` · `43,784` fresh tok · `630` reasoning | **`76.5s` · `16,129` fresh tok · `68` reasoning** | **-30.9% time · -63.2% fresh tok** | [`codex-ab-token-runs.json`](data/comparisons/codex-ab-token-runs.json) |

> **Scope & Honesty Note**: Both real Codex A/B pairs (recorded 2026-12-08) locked identical `gpt-6-luna` / `high` reasoning, identical prompt, and the real Windows `elevated` sandbox (`4 / 4` passed the independent external test gate recorded under archived key `ground_truth_pytest_pass=true`). Each is an `n = 1` paired workstation measurement (not a statistical-significance or cross-machine billing guarantee). The v2.3 reproducer [`bench/run_codex_ab_bench.py`](bench/run_codex_ab_bench.py) pins the full fixture manifest + HEAD OID and grades only the single allowed target source file inside a **fail-closed OS sandbox** (zero-capability Windows AppContainer with checked Kill-on-Close JobObject, or Linux `bwrap` masking `/home` & `/root` with `--tmpfs`) using golden stdlib `unittest`. Published v2 evidence gates require a real OS sandbox (`windows_appcontainer` or `linux_bwrap`); `--allow-unsandboxed-eval` is strictly local-debug only (`trial_valid=false`).

---

## Step-by-Step Optimizations with Inline Before/After Visuals

Each step below embeds its empirical Before-vs-After comparison right where you execute it. Running `scripts/audit.py --phase step --step <STEP_ID> --lang en` on your own machine immediately renders the same style of live comparison for your workstation.

### Step 1 (P0 Blocker): Shell & Sandbox Foundation — System-Wide PowerShell 7.6.10 LTS (MSI)

- **Why**: Per-user MSIX / Microsoft Store PowerShell lives under `WindowsApps`, where restricted sandbox tokens (e.g. Codex Windows elevated sandbox) fail with `CreateProcessAsUserW failed: 5 (Access Denied)`.
- **Fix**: Install official x64 MSI (`C:\Program Files\PowerShell\7\pwsh.exe`, patching `CVE-2026-121675` and hitting DSH's priority #1 path), verify exit code `0`, then remove per-user MSIX. Invoke non-interactive calls with `-NoProfile -NonInteractive`.
- **Rollback**: Uninstall PowerShell 7.6.10 MSI and reinstall MSIX if needed.
- **Verify live**: `python -X utf8 scripts/audit.py --phase step --step step1_shell --baseline ./local-audit/baseline.json --lang en`

![Step 1 Before vs After](assets/charts/en/step1_shell.svg)

---

### Step 2 (L1 Must-Do): Modern Search Toolchain + Sandbox-Readable Path + `.ripgreprc`

- **Why**:
  1. Stock Windows lacks `rg` and `fd`, forcing agents onto slow recursive PowerShell or unbounded `git grep`;
  2. **Empirical Windows Sandbox Pitfall**: Even if you ran default `winget install BurntSushi.ripgrep.MSVC`, WinGet puts `rg.exe`/`fd.exe` inside per-user `%LOCALAPPDATA%\Microsoft\WinGet\Packages\`, which **Codex's Windows `elevated` sandbox account (`CodexSandboxUsers`) cannot read** — causing `rg` to fail silently and fall back to `git grep` dumping hundreds of KB of minified bundles into context!
- **Fix**:
  1. Install `rg` and `fd` (for Codex Windows sandbox users, mirror binaries to `C:\Tools\bin` on system PATH while preserving WinGet originals);
  2. **Critical Windows Additive-ACL Trap**: Folders under `C:\`, `D:\`, or `C:\ProgramData` inherit `Authenticated Users:(M)/(F)` or `Users:(W)` — running only `icacls /grant RX` leaves write access open to sandbox accounts! Break inheritance (`icacls /inheritance:r`) using the hardened `C:\Program Files\` ACE template (`SYSTEM/Administrators:F`, `Users/CodexSandboxUsers/ALL APPLICATION PACKAGES:RX`) and prove closure with `python -X utf8 scripts/reconcile.py --mode verify` (see [`ADR-008`](docs/decisions/ADR-008-declarative-reconciler-and-wsl-architecture.md));
  3. Configure `.ripgreprc` (`--max-columns=150`, `--max-columns-preview`, `--smart-case`) via `RIPGREP_CONFIG_PATH` (`C:\ProgramData\ripgrep\ripgreprc` for sandbox visibility).
- **Rollback**: Remove the added PATH entry and `RIPGREP_CONFIG_PATH`.
- **Verify live**: `python -X utf8 scripts/audit.py --phase step --step step2_search --baseline ./local-audit/baseline.json --lang en`

![Step 2 Search Micro-Benchmark](assets/charts/en/step2_search.svg)

#### Real On-Device Codex A/B #1: Default Windows vs Sandbox-Readable `rg`/`fd` + `.ripgreprc` + Concise Rules

Across a realistic 620+ file repo (including 6 minified JS bundles & 300 vendor stubs), locking `gpt-6-luna` / `high`:
- **Before**: Call #1 (`rg`) failed in sandbox, forcing fallback to `git grep` which injected **752.5 KB** of vendor/minified noise into context (`110.0s`, `6` shell calls, `32,905` fresh input tokens).
- **After**: Call #1 (`rg`) returned just **623 bytes** of clean matches — cutting shell stdout noise **-99.3% (`758.9 KB → 5.0 KB`)**, fresh input tokens **-48.5%**, cached input tokens **-36.7%**, and wall time **-30.6%**, with both arms passing the archived external test gate (`ground_truth_pytest_pass=true`; v2.2 reproducer grades inside an OS-sandboxed golden stdlib `unittest` runner).

![Real A/B #1 Toolchain Token Comparison](assets/charts/en/ab01_toolchain_token.svg)

---

### Step 3 (L1 Must-Do): UTF-8 Encoding, Git Hygiene & Fast Package Manager `uv`

- **Why**: Non-UTF-8 Windows code pages corrupt CJK/UTF-8 files in Python and PS 5.1; Git escapes non-ASCII filenames by default and stalls on large working trees; stock `venv` / `pip` waste seconds per run.
- **Fix**:
  1. Persist User env vars `PYTHONUTF8=1`, `PYTHONIOENCODING=utf-8`, and same-volume `UV_CACHE_DIR`;
  2. Set `git config --global core.quotepath false`, `core.longpaths true`, `core.fscache true`, `core.untrackedCache true`, `core.fsmonitor true`;
  3. Install `uv` for fast virtualenvs and warm hardlink dependency sync.
- **Rollback**: `git config --global --unset <key>` and clear added User env vars.
- **Verify live**: `python -X utf8 scripts/audit.py --phase step --step step3_encoding_git --baseline ./local-audit/baseline.json --lang en`

![Step 3 Python uv Before vs After](assets/charts/en/step3_uv_cache.svg)

---

### Step 4 (L1 Must-Do): Concise Anti-Poisoning `AGENTS.md` (Real Token Breakdown)

- **Why**: Auto-generated `/init`-style instruction files (300–500+ lines) with stale path notes and "always run the full test suite" rules induce extra searches, wasted reasoning, and massive Token bloat — even when `rg` and `fd` are already installed.
- **Fix**:
  1. Keep one `<100`-line root `AGENTS.md` plus a 1-line `CLAUDE.md` (`@AGENTS.md`) — **never** duplicate into `GEMINI.md` or `CODEBUDDY.md`;
  2. Lead with **"Code and real command output always override docs"** and enforce minimal targeted test execution.
- **Verify live**: `python -X utf8 scripts/audit.py --phase step --step step4_uv_rules --baseline ./local-audit/baseline.json --lang en`

#### Real On-Device Codex A/B #2: Both Arms Have Sandbox-Readable `rg`/`fd` — Isolating 380-Line Stale `AGENTS.md` + Raw `rg` vs 5-Rule Anti-Poisoning `AGENTS.md` (7 Physical Lines) + `.ripgreprc`

- **Before**: Even with `rg`, missing `.ripgreprc` dumped **753.1 KB** of minified noise on call #1, and stale `AGENTS.md` triggered extra searches plus full 20-module test discovery (`263,176` total input / `43,784` fresh input, `1,747` output incl. `630` reasoning tokens, `110.7s`).
- **After**: Call #1 returned **414 bytes** and targeted the exact failing test — cutting fresh input tokens **-63.2% (`43,784 → 16,129`)**, total input **-64.5%**, output tokens **-56.4%** (reasoning tokens `630 → 68`, **-89.2%**), and wall time **-30.9%**, with both arms passing the archived external test gate (`ground_truth_pytest_pass=true`).

![Real A/B #2 Context & Rules Token Comparison](assets/charts/en/ab02_context_token.svg)

---

### Step 5 (L3 Optional Dual-Track): WSL2 FS Boundary & PATH Cleanup

- **Why**: Accessing `/mnt/c` or `/mnt/d` inside WSL2 crosses the 9P bridge (up to 106× slower); default `appendWindowsPath=true` injects 35 Windows directories into Linux `PATH`.
- **Fix**:
  1. Keep active Linux repos strictly on native `ext4` (`~/projects`); never mount `\\wsl.localhost` inside Windows native sandboxes;
  2. Set `[interop] appendWindowsPath=false` in `/etc/wsl.conf` (plus `automount=false, interop=false` for hardened distros), install native Linux `rg`, `fd`, `uv`, `jq`, `sqlite3`, `bwrap`, `socat`, `/etc/ripgreprc` (`0644`), and `inotify=512`.
- **Rollback**: Restore `/etc/wsl.conf` backup and run `wsl --terminate <Distro>`.
- **Verify live**: `python -X utf8 scripts/audit.py --phase step --step step5_wsl2 --baseline ./local-audit/baseline.json --wsl-distro <Distro> --lang en`

![Step 5 WSL2 Before vs After](assets/charts/en/step5_wsl2.svg)

---

### Step 6 (Per-Harness): Targeted Fixes Across All 7 Harnesses

`scripts/audit.py` automatically detects which Harnesses are installed on your machine and scopes recommendations strictly to them. Full check/fix/rollback commands live in [`data/playbooks/optimization-playbooks.json`](data/playbooks/optimization-playbooks.json) and `docs/harnesses/`:

| Harness | Common Unoptimized Pitfall | Verified Optimized State | Guide |
|---|---|---|---|
| **DeepSeek Harness (DSH)** | Unset `DSH_PERMISSION_MODE` defaults to `danger-full-access`; large-repo Git index churn (`#13245`); custom plugins/hooks can override permissions or add per-call spawn tax | Persist `DSH_PERMISSION_MODE=workspace-write`, hit system-wide `PS 7.6.10 MSI`, ignore large data dirs, and audit third-party plugins/hooks (prefer in-process early-exit fast-paths) | [`deepseek-harness.md`](docs/harnesses/deepseek-harness.md) |
| **Tencent WorkBuddy** | `skillOverrides: user-invocable-only` hiding mounted Skills; checking stale `.codebuddy`; `CODEBUDDY.md` skipping `AGENTS.md` | Clear unintended `skillOverrides`; document host env token boundary; keep `enableModelOptimization=false`; root `AGENTS.md` only | [`workbuddy.md`](docs/harnesses/workbuddy.md) |
| **OpenAI Codex** | Per-user MSIX `pwsh` Error 5; per-user WinGet `rg`/`fd` unreadable in sandbox; inherited `Authenticated Users:M` write hole on `C:\Tools` | System-wide `PS 7.6.10 MSI` + non-inheriting hardened `C:\Tools\bin` (`Users` + `CodexSandboxUsers` + `ALL APPLICATION PACKAGES:RX`) + live negative write-refusal check | [`codex.md`](docs/harnesses/codex.md) |
| **Google Antigravity** | On throttled networks, Desktop updates pulling `267 MiB` remote server can hit the 15-min timeout; `wslrelay` OAuth port clash; sandbox hiding `~/.ripgreprc` | Loopback SSH + `ProxyCommand` + `/etc/ripgreprc` + `[wsl2] localhostForwarding=false` + `2.42+` dynamic parallel pre-warmer & zero-wakeup sentinel; real-dir `antigravity-acp` for CC Switch | [`antigravity.md`](docs/harnesses/antigravity.md) |
| **OpenCode** | Bundled `opencode-cli.exe` hidden inside versioned `%APPDATA%` directory (`where opencode` fails); CP936 console encoding friction | Bind `"shell": "pwsh"` (or explicit path) in `~/.config/opencode/opencode.jsonc` + version-resilient `C:\Tools\bin\opencode.cmd` shim + 4/4 `~/.agents/skills/` live-verified (`audit.ps1` common token-suffix check = `false`) | [`opencode.md`](docs/harnesses/opencode.md) |
| **Zhipu ZCode** | Idle WSL daemon retaining 1.5–1.8 GB RAM after closing GUI; GUI-only without headless CLI | Verify `nativeSearchEnhancementsEnabled`, native WSL CLI tools, sentinel auto-reap (`zcode stop --json`); **runtime explicitly marked unverified** | [`zcode.md`](docs/harnesses/zcode.md) |
| **Anthropic Claude Code** | Git Bash login shell loading 83 `__git*` functions (>1s cold start); dual-process Windows PS tool overhead | 4-line non-interactive guard in `~/.bashrc` (`83 → 0`, full interactive preserved); optional `CLAUDE_CODE_USE_POWERSHELL_TOOL=0` and `idleCompaction: false` | [`claude-code.md`](docs/harnesses/claude-code.md) |

---

### P3 Anti-Patterns (Strictly Prohibited)

- **No lossy CLI output-rewriting proxies (RTK / Headroom / Caveman)**: Multi-source paired studies show +6.8% to +48.4% net cost inflation from re-reads.
- **No mid-task model/MCP churn or premature auto-compaction**: Preserving Prompt Cache prefix dominates real bills; use `/rewind` on dead ends.
- **No disabling OS sandboxes, Windows Defender, or downgrading model/reasoning effort**.

---

## Agent-First Repository Architecture

Modeled after [`anthropics/skills`](https://github.com/anthropics/skills), [`obra/superpowers`](https://github.com/obra/superpowers), and [`llms.txt`](https://llmstxt.org/), reusing upstream tools rather than reinventing wheels ([`research/UPSTREAM_REUSE.md`](research/UPSTREAM_REUSE.md)):

```text
harness-foundry/
├── README.md / README.en.md          # Pure-Chinese & Pure-English entrypoints with inline step SVGs
├── llms.txt                          # Machine-readable map so any AI agent bootstraps in <10s
├── AGENTS.md / CLAUDE.md             # Concise repo rules (<100 lines)
├── scripts/
│   ├── hf.py                         # Unified 3-stage entrypoint: diagnose -> plan -> verify (4 sandbox backends + Win Home Hyper-V generator)
│   ├── hf_common.py                  # Shared stdlib layer (string-aware JSONC, redaction, default-deny ACL & Win32 token checks)
│   ├── audit.py                      # Zero-dep auditor & visualizer: baseline -> step visual -> summary
│   ├── reconcile.py                  # Declarative desired-state reconciler (live write-refusal, AppContainer & WRITE_DAC checks)
│   ├── sentinel.py                   # Zero-wakeup self-healing sentinel (strictly read-only default; opt-in prewarm/reap)
│   ├── wsl_agy_prewarm.py            # Parallel 20-stream pre-warmer supporting Antigravity 2.38 & 2.42+ dynamic /releases
│   ├── render_visuals.py             # Pure-stdlib bilingual SVG / terminal bar / minimal HTML renderer
│   └── generate_repo_charts.py       # Deterministic generator for assets/charts/{zh,en}/*.svg
├── spec/desired-state.json           # Single declarative desired-state manifest (schema-validated)
├── assets/charts/{zh,en}/            # Pure-Chinese & Pure-English Before/After & Summary SVGs
├── data/comparisons/                 # Controlled step micro-benchmarks & real Codex A/B Token runs
├── data/playbooks/                   # 20 prioritized (P0→L1→L2→L3→P3) 7-Harness playbooks
├── bench/                            # Reproducible Tier-0, Codex A/B, and unified CI gate validator
├── tests/                            # Cross-platform stdlib unit tests (ACL/redaction/auto-discovery)
├── .agents/skills/                   # AAIF reusable Skills (Windows / WSL2 / Dual-Track / Remediation)
├── docs/                             # Deep reports, 7-Harness guides, ADR-001~008
└── research/                         # Immutable raw archives (SHA-256 locked) & evidence ledger
```

---

## FAQ & Explicit Engineering Scope Boundaries

| Question | Direct Answer |
|---|---|
| **No Python 3.10+ yet (or broken `python` stub)?** | Start with the pure PowerShell zero-write preflight: `powershell.exe -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File .agents/skills/windows-agent-preflight/scripts/preflight.ps1`, then install standalone Python via `winget` or `uv`. |
| **PowerShell 5.1 rejects `&&`?** | Windows PowerShell 5.1 does not support `&&`. Every prompt and snippet in this repo uses separate commands so PS 5.1 and pwsh 7 both work out of the box. |
| **Do I need Administrator / UAC?** | **No** for all audits, dry-runs, and user-level fixes (UTF-8, Git, `uv`, WorkBuddy, DSH env). UAC is needed **only** if you opt into machine-wide `C:\Tools\bin` mirroring, NTFS ACL hardening, or Machine PATH updates. |
| **How do I undo changes?** | Every remediation script captures pre-mutation backups (`icacls /save`, `reg export`, timestamped `.bak`) and incrementally writes a runnable `rollback-*.ps1` before mutating files. |
| **Why doesn't `apply.ps1` enforce Authenticode signatures on `rg`/`fd`/`jq`?** | Official upstream releases of `rg.exe`, `fd.exe`, and `jq.exe` are unsigned binaries. `apply.ps1` enforces WinGet package prefix matching, unambiguous single-source resolution, and SHA-256 display in dry-run without turning a lightweight offline helper into an online package manager. |

---

## Safety Guarantee, Zero-Skip Dual-OS CI & Contributing

- **Safety & Reversibility First**: Every audit script is strictly zero-write (`-B` guarantees zero bytecode writes even with a cold pycache); every mutation script requires explicit approval, backs up targets first, and incrementally writes a runnable rollback script. Zero credentials/tokens/custom WSL distro names leaked, zero Defender or sandbox downgrades.
- **Zero-Skip Dual-OS CI**: Every push and PR runs [`bench/validate_repo.py`](bench/validate_repo.py), all 7 Draft 2020-12 JSON Schemas, cross-platform stdlib unit tests + **live OS-sandbox integration tests (`HF_REQUIRE_OS_SANDBOX=1` on both Linux `bwrap` and Windows AppContainer with 0 skipped tests)**, cold-pycache `sys.addaudithook` zero-write checks, and live `windows-latest` PowerShell **`ConstrainedLanguage`** smoke tests.
- **Need Help or Want to Contribute?** Use our zero-PII [GitHub Issue chooser](https://github.com/EarthSeek/harness-foundry/issues/new/choose), or run locally before opening a PR (two separate commands for PowerShell 5.1 compatibility):
  - `python -B -X utf8 bench/validate_repo.py`
  - `python -B -X utf8 -m unittest discover -s tests -v`
  See [`CONTRIBUTING.md`](CONTRIBUTING.md), [`CHANGELOG.md`](CHANGELOG.md), and [`ADR-008`](docs/decisions/ADR-008-declarative-reconciler-and-wsl-architecture.md).
- **Public Repository**: [`EarthSeek/harness-foundry`](https://github.com/EarthSeek/harness-foundry) (Apache-2.0 License)
