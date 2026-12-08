<div align="right">

[简体中文](README.md) | **English**

</div>

# Windows AI Agent Execution Optimization

> **An empirical comparative benchmark suite, zero-build visual analytics dashboard, and prioritized 6-Harness optimization playbook for Windows 11 + WSL2 AI coding agents.**

This repository systematically reduces command failures, shell/encoding retries, sandbox ACL errors, 9P filesystem stalls, and wasted prompt-cache churn across **6 major AI coding agent Harnesses** — **OpenAI Codex, DeepSeek Harness (DSH), Tencent WorkBuddy, Google Antigravity, Zhipu ZCode, and Anthropic Claude Code** — while strictly enforcing three non-negotiable redlines: **never downgrade model tier, never lower reasoning effort, and never disable OS sandboxes or antivirus protection.**

- **Planned Public Home**: `EarthSeek/windows-agent-optimization` (MIT License; currently verified locally before release).
- **Architecture ([`ADR-006`](docs/decisions/ADR-006-empirical-benchmark-analytics-repository.md))**: Five lightweight, zero-backend layers — `schemas/` (Draft 2020-12 contracts) → `data/` (sanitized benchmarks, 6-Harness telemetry & prioritized playbooks) → `bench/` (stdlib-only Python 3.10+ runners & CI validator) → `site/` (zero-build bilingual `zh-CN` / `en` ECharts 5 visual dashboard) → `.agents/skills/` & `docs/` (machine- and human-consumable entrypoints).

---

## 1. Fastest Start: Let Your Own Local Agent Self-Audit (Zero-Write)

Want actionable results immediately? You do **not** have to read dozens of tables first:

1. **Copy-Paste Prompt directly from GitHub**: Open [`docs/AGENT_SELF_AUDIT_PROMPT.md`](docs/AGENT_SELF_AUDIT_PROMPT.md) and paste the English or Chinese prompt directly into your local **Codex / DSH / WorkBuddy / Antigravity / ZCode / Claude Code**. It runs a **strictly read-only, zero-PII audit** and outputs a prioritized **`P0 → L1 → L2 → L3 → P3`** plan with exact rollback commands before touching anything.
2. **Or open the Interactive Visual Dashboard locally** (`site/index.html`, works offline via `file://` AND on GitHub Pages, with instant `简体中文 / English` switching): tick only the Harnesses you use (e.g., DSH + WorkBuddy + Codex) to auto-generate a tailored copy-paste self-audit prompt!

```powershell
# 1. Open the zero-build interactive ECharts dashboard locally (no server required)
Start-Process .\site\index.html

# 2. Reproduce the standardized 4,000-file zero-API Tier 0 benchmark on your machine
python -X utf8 bench/run_tier0_env_bench.py --wsl-distro Ubuntu --wsl-user dev

# 3. Rebuild static dashboard data and run the full local CI gate (Schema / Zero-PII / Links / SHA-256)
python -X utf8 bench/build_site_data.py
python -X utf8 bench/validate_repo.py
```

---

## 2. Headline Empirical Findings (Zero Fabricated Numbers)

| Dimension | Measured Result (Win11 24H2 `26100.4652` + WSL2) | Key Actionable Takeaway |
|---|---|---|
| **Filesystem (`ext4` vs NTFS vs 9P)** | Real 4,050 files: `rg` **`106×`** (`4,921 → 46.5 ms`) & `fd` **`42×`** (`699 → 16.6 ms`) faster on WSL2 `ext4` vs `/mnt/d` 9P; Standardized 4,000-file synthetic corpus: `rg` **`27.6×`** & `fd` **`3.84×`** faster on `ext4` vs Win NTFS | Keep active POSIX/Python repos on Linux `ext4` (`~/projects`), **never** on `/mnt/<drive>` 9P; transfer via `git bundle` or `tar` pipe |
| **WSL2 PATH Pollution (`W-05`)** | Missing-command lookup dropped `247.84 ms → 6.67 ms` (**`37.2×`**) when disabling `appendWindowsPath` (`35 → 0` `/mnt/` entries) | Set `[interop] appendWindowsPath=false` in `/etc/wsl.conf` for dedicated dev distros |
| **6-Harness Prompt Cache (`N = 11,694`)** | Observational 30-day telemetry across all 6 Harnesses: **DSH `98.9%`** (TTFT `361 ms`), **ZCode `98.0%`**, **Claude `96.9%`**, **WorkBuddy `96.6%`**, **Codex `95.7%`** (cache-inclusive adjusted), **Antigravity `90.4%`** | Prefix cache dominates 90%–99% of real token volume across every Harness — ban lossy proxies (`RTK`/`Headroom`) and mid-session model/MCP churn |
| **PowerShell Sandbox ACL (`EV-PS03`)** | Per-user MSIX `pwsh 7.7.0` fails Codex `elevated` (`CreateProcessAsUserW Error 5`, `0/2`); system-wide **`PowerShell 7.6.10 LTS MSI`** passes **`5/5 ExitCode 0`** and hits DSH `resolvePwshPath()` priority #1 | Standardize team Windows machines on `PowerShell 7.6.10 LTS (MSI)` (`C:\Program Files\PowerShell\7\pwsh.exe`) |
| **Antigravity SSH + Linux Sandbox** | Loopback `ProxyCommand` cold boot `4.98s` / warm `463ms`; live `pallets/flask` acceptance inside default Linux namespace sandbox without Win11 update: **`494/494 pytest in 3.14s`**, `uv sync` `37ms`, CC Switch `14/14` steps ingested | Mask Ubuntu `ssh.socket`, use `/etc/ripgreprc` (`0644`) for Linux sandbox visibility, and keep `~/.gemini/antigravity-acp` a **real directory** (not Junction) for CC Switch `4.0.48` |

---

## 3. Six-Harness Equal-Depth Coverage

| Harness | Tested Version | Recommended Track | Top P0 / L1 Actions (Details in [`optimization-playbooks.json`](data/playbooks/optimization-playbooks.json)) | Guide |
|---|---|---|---|---|
| **DeepSeek Harness (DSH)** | Desktop `0.14.0` / `0.2.2-rc.1` | Hybrid (`workspace-write` Win / WSL2 `dsh web`) | **P0**: Persist `DSH_PERMISSION_MODE=workspace-write` (closes fail-open `danger-full-access`); ban `minimal` persistent pwsh; `.gitignore` large dirs (`#13245`); WSL2 `dsh web` for persistent `0xC0000142` | [`deepseek-harness.md`](docs/harnesses/deepseek-harness.md) |
| **Tencent WorkBuddy** | Desktop `5.12.3` | Windows Native | **P0**: Audit real root `~/.workbuddy/settings.json` (not `.codebuddy`) for 148 file sandbox rules & `enableModelOptimization=false`; keep lean `mcp.json`; if using Code CLI, isolate `CODEBUDDY_CONFIG_DIR` & never remove Git Bash | [`workbuddy.md`](docs/harnesses/workbuddy.md) |
| **OpenAI Codex** | Desktop `26.1201.5006.0` | Windows Native (`PS 7.6.10 MSI`) | **P0**: Use `PS 7.6.10 LTS MSI` + `elevated` below Win11 `26100.9278`; never mount `\\wsl.localhost` (`#35380`) or flip global Desktop WSL (`#26149`); cap subagents at `2`; avoid `AGENTS.override.md` shadowing | [`codex.md`](docs/harnesses/codex.md) |
| **Google Antigravity** | App `2.35.1` | Dual-Track (`This Computer` + Loopback SSH) | Keep Default/Auto + recursive-delete `regex:` deny, avoid duplicate `GEMINI.md`; enable hardened WSL2 SSH (`mask ssh.socket`, `ProxyCommand`, `/etc/ripgreprc`, real-dir `~/.gemini/antigravity-acp` for CC Switch) | [`antigravity.md`](docs/harnesses/antigravity.md) |
| **Zhipu ZCode** | Desktop `4.1.2` | Dual-Track (`Ubuntu-ZCode` WSL Remote) | Verify `nativeSearchEnhancementsEnabled` in `~/.zcode/v2/setting.json`; add Linux `rg`/`fd`/`jq`/`sqlite3` without touching `.zcode/`; reclaim idle daemon RAM (`#1303`) via `zcode stop --json` | [`zcode.md`](docs/harnesses/zcode.md) |
| **Anthropic Claude Code** | CLI `2.1.327` (static) | Isolated WSL2 + Static Win Preflight | 4-line `~/.bashrc` guard (`__git*` `83 → 0`), `CLAUDE_CODE_GIT_BASH_PATH`, `CLAUDE_CODE_USE_POWERSHELL_TOOL=0`, `idleCompaction: false`; isolated WSL2 distro with `bwrap` | [`claude-code.md`](docs/harnesses/claude-code.md) |

---

## 4. Contributing & Continuous Iteration

See [`CONTRIBUTING.md`](CONTRIBUTING.md) and [`CHANGELOG.md`](CHANGELOG.md). Every Pull Request is automatically validated by [`.github/workflows/ci.yml`](.github/workflows/ci.yml) (`bench/validate_repo.py`) for JSON Schema compliance, zero-PII/UUID/secret hygiene, zero broken Markdown links, immutable raw archive SHA-256 integrity, and `agentskills.io` skill schema compliance; merges to `main` automatically rebuild and deploy the live dashboard via [`.github/workflows/pages.yml`](.github/workflows/pages.yml).

Licensed under the [MIT License](LICENSE).
