# Changelog

All notable empirical milestones, architectural decisions, and repository releases are documented in this file.

## [Unreleased] — Batch A PR (`batch-a/plan-convergence-and-telemetry-audit`)

### Added
- **Read-Only CC Switch Telemetry Baseline ([`scripts/usage_baseline.py`](scripts/usage_baseline.py))**: Strictly read-only (`mode=ro` SQLite URI, zero disk writes, zero prompt/credential export) per-Harness and per-model usage baseline analyzer. Explicitly flags USD amounts as **public-rate estimates** from local session logs rather than actual invoices, normalizes `input_token_semantics` (`0/1/2`), explains Antigravity's `20×` fresh/cache-read unit-price ratio & breakeven hit rate (`95.24%`), and provides an opt-in Codex text-only post-truncation tool-output distribution check excluding image payloads (`input_image` / `image_url` / `data:image`).
- **Plan Convergence & Rollback Regression Suite**: Added pure unit tests in [`tests/test_harness_foundry.py`](tests/test_harness_foundry.py), isolated end-to-end convergence & rollback tests in [`tests/test_integration_e2e.py`](tests/test_integration_e2e.py), and a clean-Windows convergence/rollback CI step in [`.github/workflows/ci.yml`](.github/workflows/ci.yml).
- **Lossless History Archive ([`docs/archive/STATUS_HISTORY.md`](docs/archive/STATUS_HISTORY.md))**: Moved Sessions 01–28 verbatim without losing content, shrinking root [`STATUS.md`](STATUS.md) from 49.3 KB to ~4 KB (~1 page) to slash Agent cold-start token overhead.

### Fixed
- **PowerShell 7.6.10 WinGet Lock (`EV-PS01`)**: Verified `winget show --id Microsoft.PowerShell --version 7.6.10.0 --source winget --installer-type wix --scope machine` on Windows 11 (`PowerShell-7.6.10-win-x64.msi`); updated [`scripts/hf.py`](scripts/hf.py) and [`data/playbooks/optimization-playbooks.json`](data/playbooks/optimization-playbooks.json) to lock `--version 7.6.10.0 --installer-type wix --scope machine` instead of unpinned `winget install Microsoft.PowerShell` (which resolves to `7.7.1.0` MSIX).
- **8 Plan Convergence & Target-Repo Bugs ([`scripts/hf.py`](scripts/hf.py) & [`scripts/audit.py`](scripts/audit.py))**:
  - `step2_search` now writes `%USERPROFILE%\.ripgreprc` (`--max-columns=150`) and sets `RIPGREP_CONFIG_PATH` (plus Codex sandbox shadowing caveat).
  - `step3_encoding_git` now sets `core.fscache true` and removes global `core.fsmonitor true` (`EV-CX01` Codex sandbox IPC compatibility).
  - Added `--target-repo <DIR>` so `step4_uv_rules` audits the user's own project `AGENTS.md` rather than silently grading `harness-foundry`'s own `AGENTS.md`.
  - Removed broken `verify_cmd` dependency on uncreated `./local-audit/baseline.json`; `audit.py --phase step/summary` now emits an actionable message when `--baseline` is missing.
  - `hf.py verify --backend auto` now transparently records `requested_backend` and `execution_kind` (`live_local_verify` vs `workflow_or_config_generator`).

### Changed
- **Honest A/B & RTK Attribution**: Preserved every original raw number in [`data/comparisons/codex-ab-token-runs.json`](data/comparisons/codex-ab-token-runs.json) while explicitly stating `n=1` pair multi-variable scope, Codex's 10,000-token (~40 KB) single-tool-output truncation (so `752.5 KB`/`753.1 KB` are raw pre-truncation `aggregated_output`), and benchmark vs README `.ripgreprc` differences; regenerated all 14 SVGs. Corrected PointFive (`arXiv:2607.12161`) RTK numbers (`RTK-ML +6.8%`, `Headroom +48.4%`, vanilla `RTK -2.7%` non-significant). Slimmed `README.md`, `README.en.md`, and `llms.txt`.

## [2.5.0] - 2026-12-21 — Single-Entry Layered Hubs & Multi-Harness Empirical Troubleshooting Distillations

### Added — High-Star Single-Entry Routing + 3 Layered Hubs
- [`docs/TROUBLESHOOTING.md`](docs/TROUBLESHOOTING.md): Unified symptom-first troubleshooting hub mapping 12 real Windows/WSL2 errors (`Error 5`, `fsmonitor_ipc__send_query`, MSYS2 `0xC0000022`, headless `pwsh -NoProfile` `gb2312` garbling, Electron `node.cmd` `|`/`||` parsing, sandboxed PS 5.1 `SecurityException`, WSL `/etc/ripgreprc`, OAuth `EADDRINUSE`, `\\wsl.localhost` `mountFsTab`, `uv`/`py` skew, additive NTFS ACL) to root cause, minimal fix, and exact rollback.
- [`docs/AGENT_RULES_AND_CONSTRAINTS.md`](docs/AGENT_RULES_AND_CONSTRAINTS.md): Ready-to-copy bilingual `<100`-line `AGENTS.md` templates, 4-Shell pitfall table, and P3 Prompt-Cache anti-patterns.
- [`docs/AUTOMATION_AND_STANDARDS.md`](docs/AUTOMATION_AND_STANDARDS.md): Single architectural map connecting `scripts/hf.py`, declarative `spec/desired-state.json` + `reconcile.py`, zero-wakeup `sentinel.py`, 4 AAIF Skills, 7 Draft 2020-12 Schemas, and zero-skip Dual-OS CI.
- Wired all 3 layered hubs into top navigation and routing tables across `README.md`, `README.en.md`, `llms.txt`, and `bench/validate_repo.py`.

### Empirical Multi-Harness Findings & Script Fixes
- **Preflight Sandboxed PS 5.1 Fix**: Wrapped `Get-ExecutionPolicy -Scope CurrentUser` in `.agents/skills/windows-agent-preflight/scripts/preflight.ps1` with `try/catch [System.Security.SecurityException]` so sandboxed PowerShell 5.1 cleanly emits `unavailable_access_denied` instead of throwing an error or returning an empty string (`EV-CX04`).
- **Universal Sandbox & Encoding Evidence (`research/EVIDENCE_LEDGER.md`, `docs/harnesses/{codex,opencode,deepseek-harness}.md`)**:
  - `EV-CX01`: Documented cross-identity `git fsmonitor--daemon` Named Pipe IPC denial inside Codex Windows sandbox (`-c core.fsmonitor=false` / repo-local override while retaining `untrackedCache`/`fscache`).
  - `EV-CX02`: Documented MSYS2 `NtCreateDirectoryObject(\BaseNamedObjects\msys-...): 0xC0000022` as expected Windows sandbox kernel isolation (confirming system-wide `pwsh` MSI as the sole native Codex Windows shell).
  - `EV-OC01`: Documented OpenCode's hardcoded `pwsh -NoLogo -NoProfile` + POSIX `LC_ALL=C.UTF-8` mismatch on non-UTF-8 Windows, including controlled `CREATE_NO_WINDOW` proof that neither `$PROFILE` nor `HKCU\Console\CodePage=65001` overrides OEM CP936 fallback.
  - `EV-H19`: Documented Electron `.desktop-bin\node.cmd` `cmd.exe` re-parsing of inline `|` / `||` in `node -e`.

## [2.4.0] - 2026-12-21 — Unified 3-Stage Product Surface (`Diagnose -> Plan -> Sandbox Verify`) & Universal Windows Home Hyper-V Generator

### Added & Upgraded
- **Unified 3-Stage Thin CLI ([`scripts/hf.py`](scripts/hf.py), [`ADR-009`](docs/decisions/ADR-009-three-stage-diagnose-plan-sandbox-verify.md))**:
  - **`diagnose`** (strictly zero-write, zero-WSL-wakeup, zero-PII): Combines host/7-Harness diagnosis, reconciler drift summary, progressive tier overview, and passive capability detection across 4 verification backends (`local`, `wsl2-clone`, `windows-sandbox`, `hyperv-vm`).
  - **`plan`** (strictly zero-write): Progressive `--tier all | p0 | user | admin | wsl2 | harnesses` dry-run output with exact check, apply, rollback, and post-step verify commands — empowering both humans and lightweight AI agents to start with zero-UAC `--tier user` and advance step-by-step.
  - **`verify`** (pluggable `--backend auto | local | wsl2-clone | windows-sandbox | hyperv-vm`, strictly zero-write unless `--emit-dir` is explicitly passed):
    - `local`: live `reconcile --mode verify` (negative write-refusal, `WRITE_DAC`, AppContainer detection, 11 core tools);
    - `wsl2-clone`: non-destructive `wsl --export / --import` ephemeral clone workflow;
    - `windows-sandbox`: generates valid read-only repo-mapped, network-disabled `.wsb` XML;
    - `hyperv-vm`: universal **Windows 10/11 Home** servicing scanner (`CurrentBuild.UBR` exact/numeric-max matching + XML sub-package verification) that dynamically generates a **CRLF, zero-`if(...)`-trap, top-level `RC=%ERRORLEVEL%` (`0`/`3010`), `/NoRestart`, WSL2-preserving** one-time `.bat` installer + reversible rollback commands + RAM-aware Fixed-RAM & Enhanced Session guide.
- **Product-First Entrypoints (`README.md`, `README.en.md`, `llms.txt`, `docs/AGENT_SELF_AUDIT_PROMPT.md`)**:
  - Elevated `Diagnose -> Plan -> Sandbox Verify` as the 3-command top entrypoint (plus 1-line pure-PowerShell zero-Python fallback), keeping all inline Before/After SVGs, 7-Harness guides, and underlying `audit.py`/`reconcile.py`/`sentinel.py` workflows 100% intact.
- **Expanded Tests & CI Zero-Write Coverage**:
  - Added 5 unit tests in `tests/test_harness_foundry.py` (including permanent cmd.exe `if (...)` & CRLF regression guard for generated Home Hyper-V `.bat`, `.wsb` XML validation, numeric `.mum` version ordering, and zero-UAC `user` tier isolation) and expanded `sys.addaudithook` cold-pycache zero-write CI checks to cover 6 commands including `hf.py diagnose / plan / verify`.

## [2.3.0] - 2026-12-21 — Real Zero-Skip OS-Sandbox CI, Deep Hardening & External User Onboarding Upgrade

### Security, OS-Sandbox Isolation & Correctness
- **B2 — Zero-Skip Dual-OS Kernel Sandbox CI, Checked JobObject, Linux Home Masking & Strict v2 Gate**:
  - `bench/run_codex_ab_bench.py`: Enforced strict Win32 return-value checks on `CreateJobObjectW`, `SetInformationJobObject`, and `AssignProcessToJobObject` (terminating the suspended child and failing closed on any failure).
  - `bench/run_codex_ab_bench.py`: Hardened `_run_in_linux_bwrap()` with `--tmpfs /home --tmpfs /root` (plus `Path.home()` if outside them), selectively re-binding only Python's own runtime prefix when Python resides under `$HOME`; extended `tests/test_integration_e2e.py` to verify host home invisibility on BOTH Windows and Linux.
  - `bench/run_codex_ab_bench.py`, `bench/validate_repo.py`, `schemas/codex-ab-token-runs.schema.json`: Enforced that published v2 A/B evidence requires `eval_sandbox` in `{"windows_appcontainer", "linux_bwrap"}` (`unsandboxed_opt_in` stays local-debug only with `trial_valid=false`).
  - `.github/workflows/ci.yml` & `tests/test_integration_e2e.py`: Added `HF_REQUIRE_OS_SANDBOX=1` across all 4 CI jobs (granting `ALL APPLICATION PACKAGES:RX` on the ephemeral GitHub `windows-latest` runner's Python directory) so BOTH Linux `bwrap` and Windows AppContainer run **0 skipped tests** on every push.
- **H4 / H3 / B1 / H6 / H7 / M2 / M4 / M5 — Real-Bug Closures**:
  - `scripts/reconcile.py`: Checked `exc.winerror` BEFORE `isinstance(exc, PermissionError)` in `_exclusive_write_probe()` so Windows `WinError 19` (write-protect) and `WinError 32` (sharing violation) never false-pass as ACL refusal; failed closed when non-elevated Windows `WRITE_DAC` returns unknown (`None`) and tracked `unknown_write_dac` in `--strict-unverified`.
  - `scripts/hf_common.py` & `scripts/reconcile.py`: Added Win32 `TokenIsAppContainer` (`is_windows_appcontainer_token`) so running `reconcile.py --mode verify` from inside a same-SID AppContainer sandbox cleanly classifies private `uv` cache refusal as `isolated_inside_appcontainer`.
  - `scripts/hf_common.py`, `audit.ps1`, `apply.ps1`: Upgraded non-admin write ACE detection from principal blacklisting to **admin-allowlist default-deny** (catching any named non-admin account like `HOST\alice:(M)` while exempting only built-in admin principals and inherit-only `CREATOR OWNER:(IO)`).
  - `apply.ps1`: Checked `$LASTEXITCODE` on `/remove:g`, initialized and appended rollback scripts incrementally BEFORE each file write, and fixed `SyncToolMirror` so all-skipped runs report `status=all_skipped_nothing_verified` (exit `2`) instead of `already_synced`.
  - `scripts/wsl_agy_prewarm.py`: Defaulted `can_skip = False` so same-size binaries NEVER skip or claim `"verified"` without an actual SHA-256 or GCS MD5 digest match.
  - `scripts/audit.py` & `scripts/hf_common.py`: Tightened WSL boolean probe parsing to `{"0", "1"}` (preventing `>4/4` score distortion), redacted custom `target_distro` names in saved `baseline.json` (matching `sentinel.py`), added string-aware JSONC trailing-comma stripping (`loads_jsonc`) removing the nested-key regex fallback, and aligned WorkBuddy managed `skillOverrides` scope in `audit.ps1`.
  - Quickstart & CI: Standardized `python -B -X utf8` across all read-only commands and verified cold-pycache zero-write under `sys.addaudithook`.

### External User Experience: Prompts, Workflows & GitHub Issues
- **5-Scenario Bilingual Prompt Library (`docs/AGENT_SELF_AUDIT_PROMPT.md`)**: Replaced the single generic prompt with 5 ready-to-copy PowerShell-5.1-safe (`-B -X utf8`, no `&&`) workflows (Full 3-Phase Optimization, 60s Strictly Zero-Write Check, Single-Harness Fix, WSL2 Dual-Track, and Zero-PII Issue Diagnostic Pack) plus a 4-item AI Recovery Guide.
- **3-Path Onboarding & FAQ (`README.md`, `README.en.md`, `llms.txt`)**: Added a 30-second 3-Path Chooser (AI handoff / 3 CLI commands / 4 reusable Skills), a 5-question FAQ (including no-Python fallback, PS 5.1, UAC scope, rollback, and explicit engineering scope boundaries), and an Intent Quick Router in `llms.txt`.
- **Upgraded GitHub Community Templates (`.github/ISSUE_TEMPLATE/`, `.github/PULL_REQUEST_TEMPLATE.md`, `CONTRIBUTING.md`)**: Added `config.yml` chooser links and bilingual `bug-or-help.yml` (with built-in zero-write diagnostic commands & Zero-PII checkbox), updated `harness-regression.yml` from 6 → **7 Harnesses (+OpenCode)**, and replaced stale `build_site_data.py` references in `PULL_REQUEST_TEMPLATE.md` with real `generate_repo_charts.py`, `validate_repo.py`, and `unittest` checks.

## [2.2.0] - 2026-12-21 — Complete Adversarial Re-Review Closure (OS-Sandboxed B2, Zero-Write AuditHook, Owner/WRITE_DAC & Provenance CI)

### Security, Isolation & Correctness
- **B2 — OS-Sandboxed Golden Evaluator & Strict Quality Gate (`bench/run_codex_ab_bench.py`, `bench/validate_repo.py`)**:
  - Fixed golden discovery root with `-t .` (`unittest discover -s tests -t . -q`) and added real end-to-end positive tests for both AB-01 and AB-02.
  - Added OS-level fail-closed execution isolation for untrusted target code: **0-capability Windows AppContainer + Kill-on-Close JobObject** (kernel-blocking `%USERPROFILE%`, read-only golden dir writes, and outbound sockets with `WSAEACCES 10013`) and Linux `bwrap --unshare-net --ro-bind`, failing closed unless `--allow-unsandboxed-eval` is explicitly opted in.
  - Added immutable fixture pinning (`base_commit_oid` + complete `{rel_path: sha256}` manifest) catching agent `git commit`, renames, additions, and deletions outside the single allowed source file; hardened `validate_repo.py` to reject conflicting `pytest`/`unittest` gate keys, `trial_valid=false`, `tamper_detected=true`, nonzero exit codes, or `turns<1`.
- **B1/M1/M4/M5 — Strictly Zero-Write Entrypoints & Safer Pre-Warmer (`scripts/hf_common.py`, `scripts/sentinel.py`, `scripts/wsl_agy_prewarm.py`)**:
  - Added `sys.dont_write_bytecode = True` across all entrypoints before sibling imports and moved `reconcile.py --backup-dir` resolution lazily inside `--mode apply-user --approve` so `sys.addaudithook` records `0` file/directory creations during all 3 quickstart read-only commands.
  - Centralized string-aware `strip_jsonc_comments` (preserving URLs like `https://...`), PII redaction, ACL parsers, and Win32 Owner-SID / `WRITE_DAC` inspection in `scripts/hf_common.py`.
  - Fixed `sentinel.py` tab-preceded inline SSH comments, explicit/preferred SSH host selection, separated `last_observed_agy_version` from `last_prewarmed_agy_version`, and redacted paths & WSL distro names by default.
  - Fixed `wsl_agy_prewarm.py` to verify remote `sha256sum`/`md5sum` before skipping same-size binaries, create timestamped `.prev.<ts>` backups BEFORE `pkill`/lock cleanup (and for plugins with remote `.staged` `sha256sum -c`), and enforce explicit subprocess timeouts.
- **H1/H3/H4/H6/H7 — Effective Access, Sandbox-Aware Verification & Pre-Mutation Snapshots (`scripts/reconcile.py`, `scripts/audit.py`, `audit.ps1`, `apply.ps1`)**:
  - Added NTFS Owner-SID (`owner_is_admin`) and live non-admin `WRITE_DAC` (`0x40000`) verification to `reconcile.py`; added owner-aware `uv_cache` verification (`isolated_from_non_owner` vs `non_owner_write_leak`) and separated `UV_CACHE_ACCESS_DENIED` from `PYTHON_BROKEN_STUBS` in `audit.ps1`.
  - Fixed `_exclusive_write_probe` to reject `WinError 19` media write-protect as ACL refusal and always close/unlink after successful `os.open`; added `(D)/(DE)/(WDAC)/(WO)` write bits and ignored `(IO)` inherit-only ACEs; added `--strict-unverified` and `layout_not_adopted` vs `host_defect` drift categories.
  - Reordered `apply.ps1` to capture `icacls /save` BEFORE the first file write in `MachineToolMirror`, `RipgrepConfig`, and `SyncToolMirror`, abort on empty plans, require `-AllowNonWinGetPath` for unknown tool names, post-verify zero non-admin writes, and emit runnable local rollback scripts with redacted stdout.
  - Fixed `audit.py` WSL malformed-output parsing (`ValueError`), separated `static_only` (Claude Code) from verifiable scores, and added `Scope Changed` / `范围变更` badges when endpoint denominators change.
- **H8/N1/N3 — Provenance Cross-Check, Byte-for-Byte SVG CI Parity & 7-Harness Consistency**:
  - Fixed `step-before-after.json` provenance (Step 2 bound cleanly to 4,051-file `PHASE3A_EMPIRICAL_REPORT.md`; Step 3 isolated to paired P2-14 `1,732.6→1,136.7 ms` with Flask 37 ms as footnote), regenerated all 14 SVGs, added `schemas/step-before-after.schema.json` & `schemas/codex-ab-token-runs.schema.json`, enforced numeric provenance cross-checking + in-memory SVG byte-for-byte parity in `validate_repo.py`, enabled all 7 Draft 2020-12 schemas + `sys.addaudithook` zero-write checks on BOTH Linux & Windows CI, and aligned 7-Harness titles/wording across `EVIDENCE_LEDGER.md`, `ROADMAP.md`, `VALIDATION_PLAN.md`, `llms.txt`, and both READMEs.

## [2.1.0] - 2026-12-20 — Independent Codex Review Closure (B1/B2/H3-H8/M1-M5/N1-N3)

### Security & Safety Fixes
- **B1 — Strictly Zero-Write / Zero-Wakeup `sentinel.py` Default**: Default `sentinel.py --once` now runs in strictly read-only `dry_run_readonly` mode (zero directory creation, zero state writes, zero WSL wakeups, zero process actions). Active actions require explicit opt-in flags (`--write-state`, `--allow-prewarm`, `--allow-zcode-reap`), check `wsl.exe` / `tasklist.exe` exit codes, skip `#` comments in `~/.ssh/config`, verify GCS `x-goog-hash` MD5 + SHA-256 in `wsl_agy_prewarm.py` (with `.prev` backup), and back up pre-existing ScheduledTask XML prior to registration.
- **B2 — Isolated Golden Evaluator for `bench/run_codex_ab_bench.py`**: Replaced outer-host `pytest` execution on agent-writable fixtures with `evaluate_patch_isolated()`, which checks `git status --porcelain` for test/config tampering, copies ONLY the single allowed target source file into a fresh credential-free golden stdlib-`unittest` directory (`python -I`), and validates exit code, turn completion, and `reasoning_output_tokens`. Strengthened `bench/validate_repo.py` quality-gate assertions.
- **H3/H4/H5 — Hardened `reconcile.py` & `audit.ps1`**: Fixed `WinError 2` bare-command crash in `run_verify` via absolute-path resolution + timeouts; distinguished `PermissionError` / `WinError 5` from disk-full `WinError 112` via exclusive random-file probes (`os.O_CREAT | os.O_EXCL`); fixed `(DENY)` ACE and SID (`S-1-5-11` / `S-1-5-32-545`) parsing; eliminated `LEN_` hash fallback and stale `$LASTEXITCODE` inheritance in `audit.ps1`; upgraded `.wslconfig` spec/reconciler to section-aware INI parsing & in-place upsert with read-back verification (`[wsl2]` vs `[experimental]`).
- **H6 — Hardened `apply.ps1`**: Enforced WinGet package-prefix verification (no silent PATH fallback without `-AllowNonWinGetPath`), pre-ACL-mutation backup + reparse-point check, per-call `icacls` exit-code checks, managed-file-only ACL reset, redacted outputs, and `-SetMachineRipgrepConfigPath` alignment (full pre-first-file-write snapshot & `SyncToolMirror` ACL backup completed in `2.2.0`).
- **H7/H8/M1-M5 — Honest Metrics, Provenance-Locked Charts & Expanded CI**: Added `--stdout-only` to `audit.py`, fixed Step 6 regression badges & per-Harness verification, aligned `step-before-after.json` + all 14 bilingual SVGs to traceable `source_run_id`/`source_metric_ids` (`Codex elevated 0/2→5/5`, `4,051`-file `fd`/`rg`, `P2-14` `uv` cache, `4,050`-file `9P→ext4`), fixed `OC-L1-01` JSONC check, expanded `tests/test_harness_foundry.py` to 26 cross-platform tests, and upgraded `.github/workflows/ci.yml` to Python `3.10 + 3.12` matrix + real Draft 2020-12 `jsonschema` validation + live 3-command quickstart smoke.

## [2.0.2] - 2026-12-20 — Public-Repo Universalization & Privacy Cleanup

### Changed & Cleaned
- **Removed Workstation-Specific Constraints from Public Specs & Docs**:
  - Replaced private custom DSH plugin checks in `spec/desired-state.json`, `schemas/desired-state.schema.json`, and `scripts/reconcile.py` with universal `dsh_hygiene` (`DSH_PERMISSION_MODE` safety check, auto-skipped when DSH is absent).
  - Removed workstation-specific Harness exclusion lists and personal Claude launch constraints across public specs, Skills, READMEs, `audit.py`, `harnesses-matrix.json`, and `STATUS.md`, replacing them with the universal passive-audit rule ("never auto-launch interactive paid agent CLIs during passive preflight").
  - Generalized hardcoded local SSH host / WSL distro names in `data/playbooks/optimization-playbooks.json` and `ADR-008`, and added an automated public-portability/privacy regression test in `tests/test_harness_foundry.py`.

## [2.0.1] - 2026-12-20 — 7-Harness Parity (+OpenCode), Portable Auto-Discovery Spec, Cross-Platform Unit Tests & Dual-OS CI

### Changed & Added
- **First-Class 7th Harness — OpenCode (`docs/harnesses/opencode.md`, `EV-H18`, `OC-L1-01`)**:
  - Upgraded repository coverage from 6 → **7 Harnesses** (**Codex, Antigravity, DSH, WorkBuddy, OpenCode, ZCode, Claude Code**) across `docs/harnesses/`, `data/compatibility/harnesses-matrix.json`, `data/playbooks/optimization-playbooks.json` (20 playbooks), `scripts/audit.py`, `scripts/reconcile.py`, `spec/desired-state.json`, `llms.txt`, `README.md`, `README.en.md`, `docs/AGENT_SELF_AUDIT_PROMPT.md`, and `windows-agent-preflight/SKILL.md`.
- **100% Portable Desired-State Engine (`spec/desired-state.json`, `scripts/reconcile.py`, `scripts/sentinel.py`, `schemas/desired-state.schema.json`)**:
  - Replaced workstation-specific paths and WSL distro/user names with portable `auto:python_root` / `auto:git_root` / `auto:node_root` / `auto:uv_cache` tokens and dynamic `~/.ssh/config` `ProxyCommand` / WSL distro auto-discovery.
  - Added graceful skipping for optional uninstalled Harnesses (WorkBuddy, DSH, OpenCode) and non-WSL machines, plus cross-platform `winreg` guard so unit tests run cleanly on Linux/macOS/Windows.
- **Cross-Platform Stdlib Unit Tests & Dual-OS CI**:
  - Added [`tests/test_harness_foundry.py`](tests/test_harness_foundry.py) covering ACL non-admin-write regex, zero-hardcode portability gates, PII redaction, `auto:*` resolution, UTF-16LE `wsl.exe` decoding, SSH `ProxyCommand` parsing, 7-Harness matrix/playbook parity, and all Skills/JSON contracts.
  - Upgraded [`.github/workflows/ci.yml`](.github/workflows/ci.yml) to dual-OS CI (`ubuntu-latest` + `windows-latest` with live `ConstrainedLanguage` smoke execution of `preflight.ps1` and `audit.ps1`).
- **High-Star Open-Source README & Playbook Polish**:
  - Upgraded [`README.md`](README.md), [`README.en.md`](README.en.md), [`data/playbooks/optimization-playbooks.json`](data/playbooks/optimization-playbooks.json), [`CONTRIBUTING.md`](CONTRIBUTING.md), and [`docs/SKILLS.md`](docs/SKILLS.md) with GitHub CI/MIT/AAIF badges, 3-command CLI quickstart, `R-01` additive-ACL hardening warning, updated 7-Harness matrix (keeping ZCode transparently marked `Unverified`), and explicit Safety & Rollback guarantees.

## [2.0.0] - 2026-12-20 — Declarative Desired-State Engine, Additive-ACL Closure & Zero-Wakeup Sentinel

### Added
- **Declarative Desired-State Architecture ([`ADR-008`](docs/decisions/ADR-008-declarative-reconciler-and-wsl-architecture.md))**:
  - [`spec/desired-state.json`](spec/desired-state.json) & [`schemas/desired-state.schema.json`](schemas/desired-state.schema.json): Single source of truth declaring hardened non-inheriting ACLs, zero-drive-root PATH hygiene, WinGet mirror SHA-256 sync, Harness hygiene invariants, and `.wslconfig` memory hygiene.
  - [`scripts/reconcile.py`](scripts/reconcile.py): Stdlib-only reconciler (`--mode plan | verify | apply-user --approve`) featuring live **negative non-elevated write-refusal testing** (`PermissionError_AccessDenied` across protected directories) and cross-tool behavioral verification.
  - [`scripts/sentinel.py`](scripts/sentinel.py): Zero-wakeup background self-healing sentinel (auto-prewarms Antigravity WSL server only on local `app.asar` version change, reclaims idle ZCode WSL daemon RAM when `ZCode.exe` is closed, and writes sanitized drift reports).

### Security & Performance
- **Closed Windows NTFS Additive-ACL Sandbox Escape Vector (`R-01`)**: Upgraded [`windows-agent-toolchain-remediation`](.agents/skills/windows-agent-toolchain-remediation/SKILL.md) to **`v2.0`** — `scripts/audit.ps1` now flags `ACL_NON_ADMIN_WRITABLE` and verifies `ALL APPLICATION PACKAGES:RX`; `scripts/apply.ps1` breaks inheritance (`/inheritance:r`) using the hardened `C:\Program Files\` ACE template (`SYSTEM/Admins:F`, `Users/CodexSandboxUsers/ALL APPLICATION PACKAGES/ALL RESTRICTED APPLICATION PACKAGES:RX`, zero `Authenticated Users` write) with `icacls /save` backups.
- **In-Process Hook Fast-Path Pattern & Drive-Root PATH Cleanup**: Documented the fail-safe in-process early-exit fast-path pattern for custom Windows PreToolUse hooks (avoiding `~260 ms/call` `cmd.exe → python.exe` spawn overhead), eliminated drive-root PATH exposure, added version-resilient `opencode.cmd` shim, enabled `.wslconfig` `autoMemoryReclaim=gradual` + `sparseVhd=true`, and updated `bench/validate_repo.py` CI gate for `spec/desired-state.json`.

## [1.1.0] - 2026-12-19 — Public Launch (`EarthSeek/harness-foundry`), Toolchain Remediation Skill, Preflight v1.1 & Antigravity 2.42+ Dynamic Pre-Warmer

### Added
- **New Cross-Harness Skill [`windows-agent-toolchain-remediation`](.agents/skills/windows-agent-toolchain-remediation/SKILL.md) (`v1.0`)**:
  - `scripts/audit.ps1`: Strictly zero-write, zero-secret-leak, `ConstrainedLanguage`-safe line-oriented `k=v` diagnostic covering dual-view Host vs Machine+User registry PATH drift, drive-root PATH entries, broken `Scripts\python3.exe`/`pip.exe` stubs, WinGet per-user ACL risk, machine tool mirror SHA-256 drift detection, and boolean-only Harness security boundary flags.
  - `scripts/apply.ps1`: Parameterized, backup-first controlled remediation script requiring explicit `-Approve` (strict Dry-Run without `-Approve`), with elevation checks, WinGet original preservation, and explicit rollback command output.
  - `references/cross-harness-security-boundaries.md`: Evidence-graded 6-Harness security boundary & task-routing reference (OpenCode, DSH, WorkBuddy, Codex, Antigravity Windows/WSL2, with ZCode explicitly marked `未验证`).

### Changed
- **Upgraded [`scripts/wsl_agy_prewarm.py`](scripts/wsl_agy_prewarm.py) & [`windows-wsl-dual-track-routing`](.agents/skills/windows-wsl-dual-track-routing/SKILL.md) (`v1.0 → v1.1`)**: Added Antigravity `>=2.40/2.42+` dynamic `DEFAULT_UPDATER_BASE_URL/releases` resolution (solving the 2nd recurrence of the 15-minute `267.52 MiB` `language_server-linux-x64` single-stream timeout on `2.42.0`), exact `Content-Length` idempotency, and raw-byte UTF-16LE `wsl.exe` stderr decoding (preventing `UnicodeDecodeError` from Win11 `26100.9711` / WSL `3.0.5` nested-virtualization stderr warnings); documented recurrence in `WINDOWS_GUI_WSL2_BACKEND_STUDY.md` §九.3 and `EV-H17`.
- **Upgraded [`windows-agent-preflight`](.agents/skills/windows-agent-preflight/SKILL.md) (`v1.0 → v1.1`)**: Fixed self-containment outside the repository working directory (removed unqualified `scripts/audit.py` reliance), replaced destructive in-process `$env:Path` overwrite with dual-view Host vs Registry PATH resolution, achieved `ConstrainedLanguage` compatibility + `-Format kv`, and scoped the `wsl -l -v` restriction specifically to passive non-WSL preflight.
- Updated [`docs/SKILLS.md`](docs/SKILLS.md) and [`STATUS.md`](STATUS.md) with 4th Skill registration, Skill #3 `v1.1`, Win11 `26100.9711` baseline shift, and non-admin NTFS Junction mounting guidance.

## [1.0.1] - 2026-12-08 — Antigravity 2.38.0 SSH Upgrade & WSL2 OAuth Relay Collision Fix + Remote MCP/WebSearch Verification

### Added & Verified
- **Reusable Parallel Pre-Warmer ([`scripts/wsl_agy_prewarm.py`](scripts/wsl_agy_prewarm.py))**: Solves single-stream `storage.googleapis.com` throttling (`~0.09 MiB/s`) that caused Antigravity `2.38.0` SSH connect timeouts (`230.7 MiB` `language_server-linux-x64` holding `install.lock.d`) and `plugin_bin/` Marketplace spinners (`gdrive` `39.3 MiB` / `gdocs` `40.3 MiB` `context canceled`), achieving up to `2.97 MiB/s` (`33×` faster) with exact ELF & `binaries.json` SHA-256 verification.
- **WSL2 `wslrelay.exe` vs SSH OAuth Relay `EADDRINUSE` Root Fix (`P2-20`)**: Empirically verified that default WSL2 `localhostForwarding=true` lets `wslrelay.exe` hijack Linux `language_server` loopback OAuth callback ports (`127.0.0.1:42719`), breaking Google plugin Sign-in while Notion's hosted HTTPS callback succeeds; setting `localhostForwarding=false` in `%USERPROFILE%\.wslconfig` eliminates collisions permanently without breaking `ProxyCommand + socat` SSH.
- **Live Remote Capability Verification (`EV-H17`)**: Verified inside `(SSH: wsl-ubuntu26)` that remote SSH workspaces do not inherit Windows plugins/OAuth, and verified all 3 external capabilities live via official Marketplace + SSH OAuth Relay: Notion MCP (`~18s`), Google Drive/Docs OAuth + Linux sandbox proxy (`gdocs cl/999922155` & upstream `drive.googleapis.com` reachability, documenting shared project `1071006060591` transient `403 RATE_LIMIT_EXCEEDED`), and native `search_web` (`~6s` outside `bwrap`). Updated `windows-wsl-dual-track-routing` Skill & [`docs/WINDOWS_GUI_WSL2_BACKEND_STUDY.md`](docs/WINDOWS_GUI_WSL2_BACKEND_STUDY.md).

## [1.0.0] - 2026-12-08 — High-Star Agent-First Overhaul, Step-Embedded Bilingual SVGs & Real Codex A/B Token Proof

### Added
- **Agent-First Entrypoint (`llms.txt` + `scripts/audit.py` + `scripts/render_visuals.py`)**: Added root machine-readable [`llms.txt`](llms.txt) and a zero-dependency 3-phase CLI (`--phase baseline / step / summary`, `--lang zh|en`, zero-wakeup WSL2 guard) so pasting the repo URL to any AI agent reliably runs a read-only baseline, asks approval, renders immediate **Before vs After** visual proof after every single step, and finishes with an Executive Summary SVG + minimal zero-JS offline HTML report.
- **2 Real Controlled On-Device Codex A/B Token Experiments (`data/comparisons/codex-ab-token-runs.json` + `bench/run_codex_ab_bench.py`)**: Locked `gpt-6-luna` / `high` inside the real Windows `elevated` sandbox (4/4 external `unittest` passed, zero host mutation):
  - **AB-01 (Default Windows → Sandbox-Readable `rg`/`fd` + `.ripgreprc` + Concise Rules)**: `-30.6%` wall time (`110.0s → 76.4s`), `-48.5%` fresh input tokens (`32,905 → 16,948`), `-99.3%` shell stdout noise (`758.9 KB → 5.0 KB`).
  - **AB-02 (380-Line Stale `AGENTS.md` + Raw `rg` → 5-Line Anti-Poisoning Rules + `.ripgreprc`)**: `-30.9%` wall time (`110.7s → 76.5s`), `-63.2%` fresh input tokens (`43,784 → 16,129`), `-56.4%` output tokens (`-89.2%` reasoning tokens `630 → 68`), `-99.6%` shell stdout noise (`759.6 KB → 3.0 KB`).
  - **Critical Sandbox Discovery**: Empirically proved WinGet per-user `%LOCALAPPDATA%\Microsoft\WinGet\Packages\` binaries (`rg`/`fd`) and `%USERPROFILE%\.ripgreprc` are unreadable to Codex Windows `elevated` sandbox accounts (`CodexSandboxUsers`); added automated detection in `scripts/audit.py`.
- **14 Pure-Bilingual Step-Embedded SVGs (`assets/charts/{zh,en}/*.svg` + `scripts/generate_repo_charts.py`)**: Embedded Before-vs-After comparison SVGs directly inside every step of pure-Chinese [`README.md`](README.md) and pure-English [`README.en.md`](README.en.md), backed by an automated Chinese localization leak gate (`zh_leak_hits=0`) in `bench/validate_repo.py`.
- **Architecture Decision [`ADR-007`](docs/decisions/ADR-007-agent-first-step-embedded-comparisons.md)**.

### Removed
- Removed non-comparative historical cache telemetry (`six-harness-observational-profile.json`, `extract_multi_harness_profile.py`) and the bloated multi-section ECharts SPA (`site/`, `build_site_data.py`, `.github/workflows/pages.yml`) in favor of strict Before-vs-After step-embedded visuals.

## [0.5.0] - 2026-12-08 — Multilingual (zh-CN/en), Equal-Depth 6-Harness Telemetry & One-Click Agent Self-Audit

### Added
- **Multilingual Support (`site/i18n.js` + `README.en.md`)**: Added extensible zero-dependency `简体中文 / English` switcher to the visual dashboard (persisted in `localStorage`, auto-detecting locale) and a full English [`README.en.md`](README.en.md) linked from [`README.md`](README.md).
- **Equal-Depth Six-Harness Playbooks (`data/playbooks/optimization-playbooks.json` + `schemas/playbooks.schema.json`)**: Structured 19 bilingual prioritized actions (`P0 → L1 → L2 → L3 → P3`) with read-only check commands and exact rollback steps covering Global Windows, Global WSL2, **DeepSeek Harness (DSH)**, **Tencent WorkBuddy**, **OpenAI Codex**, **Google Antigravity**, **Zhipu ZCode**, and **Anthropic Claude Code**.
- **One-Click Copy-to-Agent Self-Audit Generator**: Interactive Harness-checkbox prompt generator inside `site/index.html` plus standalone bilingual copy-paste guide [`docs/AGENT_SELF_AUDIT_PROMPT.md`](docs/AGENT_SELF_AUDIT_PROMPT.md).
- **Six-Harness Observational Telemetry (`bench/extract_multi_harness_profile.py` → `data/telemetry/six-harness-observational-profile.json`)**: Zero-PII 30-day aggregate profile across **11,694 real production requests** (per-row adjusted for cache-inclusive OpenAI Responses inputs), visualizing 90.4%–98.9% Prompt Cache dominance and median latency/TTFT across all 6 Harnesses.

## [0.4.0] - 2026-12-08 — Empirical Benchmark, Visual Analytics & Continuous Iteration Platform

### Added
- **Architecture Upgrade ([`ADR-006`](docs/decisions/ADR-006-empirical-benchmark-analytics-repository.md))**: Evolved the repository into a five-layer empirical benchmark, visual analytics, practices, and skills platform while keeping zero backend server and zero frontend build dependencies.
- **JSON Schemas (`schemas/`)**: Added Draft 2020-12 schemas for Tier 0 environment benchmarks, Tier 1 real-task A/B & acceptance telemetry, and the 6-Harness compatibility matrix.
- **Structured Sanitized Datasets (`data/`)**: Migrated verified Stage A–D benchmarks, live `pallets/flask` acceptance telemetry, 6-Harness compatibility matrix, and longitudinal iteration timeline into machine-readable JSON.
- **Reproducible Stdlib-Only Benchmark Toolkit (`bench/`)**:
  - `bench/run_tier0_env_bench.py`: Deterministic 4,000-file synthetic corpus & cross-OS Win NTFS / WSL2 `ext4` / Shell / `bwrap` / PATH benchmark runner.
  - `bench/extract_tier1_telemetry.py`: Read-only zero-PII CC Switch SQLite telemetry extractor with true-billing breakdown and quality gate fields.
  - `bench/build_site_data.py` & `bench/validate_repo.py`: Dual `bundle.json` + `bundle.js` static aggregator and unified local/CI gate.
- **Zero-Build Interactive Visual Analytics Dashboard (`site/`)**: Offline (`file://`) and GitHub Pages-ready ECharts 5 dashboard with KPI cards, cross-OS filesystem/search charts (log/linear toggle & dataset switch), before/after optimization speedups, Tier 1 true-billing token/latency analytics, filterable 6-Harness compatibility matrix, and iteration timeline.
- **Open-Source GitHub Engineering (`.github/`, `LICENSE`, `CONTRIBUTING.md`)**: Added CI validation workflow, GitHub Pages auto-deploy workflow, PR checklist, and structured Issue forms.

## [0.3.0] - 2026-12-08 — Stage D Dual-Track Verification, Real Flask Acceptance & CC Switch Closure

### Added & Verified
- Hardened `Ubuntu` 26.04 loopback SSH backend (`wsl-ubuntu26`) for Antigravity `2.35.1` (`ProxyCommand` cold boot `4,977.2 ms`, warm `462.6 ms`, `ssh -T -D` SOCKS5 verified, Ubuntu `ssh.socket` masked).
- Verified `pallets/flask` end-to-end inside Antigravity default Linux Namespace sandbox without Win11 OS update (`fd`/`rg` `0.02–0.03s`, `uv sync` 14 pkgs `37ms`, `pytest 494 passed in 3.14s`).
- Fixed Linux sandbox `ripgrep` config visibility via `/etc/ripgreprc` (`W-09`) and added `Ubuntu-ZCode` non-invasive CLI foundation (`W-08`).
- Closed CC Switch `4.0.48` Antigravity dual-track tracking via real-directory `%USERPROFILE%\.gemini\antigravity-acp` + WAL-folded `sqlite3.backup()` zero-wakeup sync (`14/14` steps + native latency/TTFT ingested).
- Distilled Skill #3: `windows-wsl-dual-track-routing`.

## [0.2.0] - 2026-12-07 — Stage A/B/C Windows + WSL2 + Six-Harness Baseline & Skills #1/#2

### Added & Verified
- Stage A Windows global rollout (`P2-01..P2-14`, `PowerShell 7.6.10 LTS MSI` fixing Codex `elevated` sandbox `Error 5 → 5/5 ExitCode 0`, same-volume `UV_CACHE_DIR` `1.52×`).
- Stage B WSL2 common foundation (`W-01..W-06`, `appendWindowsPath=false` `37.2×`, 4,050-file identical corpus benchmark showing `ext4` `7.2×–10.3×` over Win NTFS and `42×–106×` over 9P).
- Stage C six-harness audits (`DSH_PERMISSION_MODE=workspace-write`, non-admin NTFS Junction mounting across all 6 Harnesses) and Skills #1 (`windows-agent-preflight`) & #2 (`wsl2-agent-preflight`).

## [0.1.0] - 2026-12-07 — Phase 0/0.5/1 Research Baseline & Codex Independent Review

### Added
- Archived 4 immutable deep research reports (`research/raw/`) with SHA-256 manifest, Evidence Ledger, Upstream Reuse Registry, ADRs `001..004`, Codex independent review closure, and Phase 1 passive baseline snapshot.
