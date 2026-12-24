# Harness Foundry — Windows & WSL2 AI Agent Compatibility & Execution Toolkit

[![Repo Validation CI](https://github.com/EarthSeek/harness-foundry/actions/workflows/ci.yml/badge.svg)](https://github.com/EarthSeek/harness-foundry/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-blue.svg)](LICENSE)
[![Python 3.10+ Stdlib Only](https://img.shields.io/badge/Python-3.10%2B%20Stdlib%20Only-3776AB.svg)](scripts/hf.py)

[简体中文](README.md) | **English** | [Detailed Guide & Benchmarks](docs/OPTIMIZATION_GUIDE.en.md) | [AI Entrypoint `llms.txt`](llms.txt) | [Troubleshooting](docs/TROUBLESHOOTING.md) | [AI Rules](docs/AGENT_RULES_AND_CONSTRAINTS.md)

> **Purpose**: Eliminate Windows 11 & WSL2 sandbox denials, CP936 encoding corruption, and hidden toolchains across 7 AI coding Harnesses (Codex, DSH, WorkBuddy, Antigravity, OpenCode, ZCode, Claude Code) via **`check` (zero-write audit) -> `fix` (item-by-item approved apply) -> `undo` (exact rollback)** — with **ZERO model downgrade, ZERO reasoning downgrade, and ZERO sandbox/Defender weakening**.

## 3 Commands Quickstart (`check` / `fix` / `undo`)

```powershell
# 1. Check workstation state (strictly zero writes; add --live for local verify, supports --strict)
python -B -X utf8 scripts/hf.py check --lang en --target-repo <YOUR_PROJECT_DIR>

# 2. List pending items (<3 KB, no scripts) -> preview one (--show for full script) -> apply approved item
python -B -X utf8 scripts/hf.py fix --lang en --target-repo <YOUR_PROJECT_DIR>
python -B -X utf8 scripts/hf.py fix <id> --lang en --target-repo <YOUR_PROJECT_DIR>
python -B -X utf8 scripts/hf.py fix <id> --apply --lang en --target-repo <YOUR_PROJECT_DIR>

# 3. List rollbackable states (works without plan or --target-repo) -> preview -> undo
python -B -X utf8 scripts/hf.py undo --lang en
python -B -X utf8 scripts/hf.py undo <id> --apply --lang en
```

> No Python 3.10+ yet? Run pure PowerShell zero-write preflight first: `powershell.exe -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File .agents/skills/windows-agent-preflight/scripts/preflight.ps1` (legacy aliases `diagnose` / `plan` / `verify` remain supported).

## Hand Off to Your Local AI Agent (PowerShell 5.1 Safe, No `&&`)

```text
Please audit and optimize my Windows / WSL2 AI coding agent environment using https://github.com/EarthSeek/harness-foundry:
1. If not cloned yet, run as two separate commands and read `llms.txt` first:
   git clone https://github.com/EarthSeek/harness-foundry.git
   cd harness-foundry
2. Run read-only `python -B -X utf8 scripts/hf.py check --lang en` and `python -B -X utf8 scripts/hf.py fix --lang en`, report the pending list, and STOP.
3. Run `python -B -X utf8 scripts/hf.py fix <id> --apply --lang en` ONLY for a single `<id>` I explicitly approve (never pass `--apply` without approval); use `undo <id> --apply` to revert.
```

## Primary Proof: Step 1 (P0) Shell Sandbox Fix

![Step 1 Before vs After](assets/charts/en/step1_shell.svg)

## Safety Commitments

- **Zero-Write by Default**: `check`, `fix`, and `undo` without `--apply` (plus `usage_baseline.py`) perform zero disk writes, zero WSL cold-starts, and zero credential reads — enforced in dual-OS CI via cold-pycache `sys.addaudithook`.
- **No Silent Elevation or Overwrites**: Items requiring Admin (UAC) or manual confirmation are always refused by `--apply`; pre-existing `.hf-bak` files are never reused or clobbered; SHA-256 rollback guards leave user-modified files untouched with backups preserved.
- **Zero-Skip Dual-OS CI**: Every push runs repo validation, 7 Draft 2020-12 Schemas, real OS-sandbox tests (Linux `bwrap` + Windows AppContainer), and `check -> fix --apply -> undo --apply` convergence/restoration on both Windows PowerShell 5.1 and pwsh 7.

## Documentation Hub

| Topic | Link |
|---|---|
| **Full Step Guide, Empirical Summary, Caveats, 7-Harness Table & WSL2 Chart** | [`docs/OPTIMIZATION_GUIDE.en.md`](docs/OPTIMIZATION_GUIDE.en.md) |
| **Symptom-first error / encoding / sandbox troubleshooting** | [`docs/TROUBLESHOOTING.md`](docs/TROUBLESHOOTING.md) |
| **Copy `<100`-line `AGENTS.md` templates & Shell pitfalls** | [`docs/AGENT_RULES_AND_CONSTRAINTS.md`](docs/AGENT_RULES_AND_CONSTRAINTS.md) |
| **Automation engine, Skills, Schemas & Dual-OS CI** | [`docs/AUTOMATION_AND_STANDARDS.md`](docs/AUTOMATION_AND_STANDARDS.md) |
| **Opt-in Extras (Windows Home Hyper-V / WSL2 Antigravity Sentinel)** | [`extras/hyperv-home/`](extras/hyperv-home/README.md) · [`extras/wsl-agy/`](extras/wsl-agy/README.md) |
| **Prompts / 7-Harness Guides / Evidence Ledger / Contributing** | [`docs/AGENT_SELF_AUDIT_PROMPT.md`](docs/AGENT_SELF_AUDIT_PROMPT.md) · [`docs/harnesses/README.md`](docs/harnesses/README.md) · [`research/EVIDENCE_LEDGER.md`](research/EVIDENCE_LEDGER.md) · [`CONTRIBUTING.md`](CONTRIBUTING.md) |
