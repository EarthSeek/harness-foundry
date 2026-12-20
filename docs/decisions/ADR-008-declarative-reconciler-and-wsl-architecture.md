# ADR-008: Declarative Desired-State Reconciliation, Additive-ACL Hardening, DSH In-Process Fast-Path & Antigravity 2.42+ / Codex MXC Evaluation

- **Date**: 2026-12-20
- **Status**: Accepted (`v2.0.0`)
- **Context**: Independent cross-Harness read-only audits by OpenCode and WorkBuddy (`2026-12-19`) surfaced four structural gaps that manual runbooks cannot sustainably close:
  1. **Windows NTFS Additive-ACL Trap (`R-01 / OPT-1`)**: Running `icacls /grant Users:RX CodexSandboxUsers:RX` on folders under `C:\`, `D:\`, or `C:\ProgramData` leaves inherited `Authenticated Users:(I)(M)/(F)` and `Users:(WD,AD)` ACEs intact. Because `CodexSandboxOffline/Online ∈ CodexSandboxUsers ⊂ Authenticated Users`, sandboxed processes still held write/modify rights over mirrored `rg.exe`/`fd.exe`/`uv.exe`/`jq.exe` and `D:\Python314`/`D:\Git`/`D:\.uv-cache`.
  2. **Manual Drift & Duplication Tax**: Three overlapping audit scripts (`audit.py`, `preflight.ps1`, `audit.ps1`) and manual maintenance tasks (mirror sync after `winget upgrade`, 15-minute post-update Antigravity WSL pre-warming, DSH patch drift after updates, idle ZCode WSL RAM bloat) imposed recurring human toil.
  3. **DSH Non-RE Hook Spawn Tax (`263.5 ms/call`)**: `~/.dsh/hooks/hooks.json` invoked `cmd.exe /c gate.cmd → python.exe` on every `pwsh`/`bash`/`write`/`edit` call even in non-reverse-engineering repositories where `ledger.jsonl` does not exist.
  4. **Platform Evolution (`Win11 26100.9711` & `Antigravity 2.42.0`)**: The workstation now meets the `26100.9278+` Codex MXC build threshold, and `Antigravity 2.42.0` introduced a native `--wsl-distro` startup switch alongside `ANTIGRAVITY_WSL_LS_PATH`.

---

## Decisions

### 1. Hardened Explicit `C:\Program Files\` ACL Template + Negative Write-Refusal Gate
- All shared read-only tool/runtime directories (`C:\Tools`, `C:\ProgramData\ripgrep`, `D:\Python314`, `D:\Git`, `D:\Tools\node24`) **must break inheritance (`/inheritance:r`)** and apply an explicit ACE set matching Windows `C:\Program Files\` defaults:
  - `NT AUTHORITY\SYSTEM:(OI)(CI)F`
  - `BUILTIN\Administrators:(OI)(CI)F`
  - `BUILTIN\Users:(OI)(CI)RX`
  - `CodexSandboxUsers:(OI)(CI)RX` (when present)
  - `ALL APPLICATION PACKAGES:(OI)(CI)RX` + `ALL RESTRICTED APPLICATION PACKAGES:(OI)(CI)RX` (AppContainer / MXC future-proof)
  - **ZERO `Authenticated Users` write/modify/full-control ACEs**; children reset via `/reset /T /C` (never `/reset` on the root directory itself).
- Per-user mutable caches (`D:\.uv-cache`) break inheritance and allow **only** `SYSTEM`, `Administrators`, and the owning desktop user SID (`F`) — preventing cross-user/sandbox wheel cache poisoning while preserving zero-friction `uv` writes.
- Verification requires **both** static `icacls` negative-write assertions (`acl_non_admin_writable=false`) **and** a live non-elevated write-refusal probe (`PermissionError` / Access Denied).

### 2. Declarative Desired-State Spec (`spec/desired-state.json`) + Reconciler (`scripts/reconcile.py`) + Zero-Wakeup Sentinel (`scripts/sentinel.py`)
- Consolidate workstation invariants into a single schema-validated manifest (`spec/desired-state.json` + `schemas/desired-state.schema.json`).
- `scripts/reconcile.py` provides `--mode plan` (read-only diff), `--mode verify` (behavioral + negative write-refusal), and `--mode apply-user --approve` (backup-first user self-healing).
- `scripts/sentinel.py` runs at logon + hourly under Limited privileges (`<300 ms` steady-state no-op, strictly zero-wakeup for stopped WSL distros):
  - Triggers 20-stream `scripts/wsl_agy_prewarm.py` **only** when local Antigravity `app.asar` version changes (eliminating recurring 15-minute SSH timeouts);
  - Reclaims idle ZCode WSL daemon RAM (`zcode stop --json`, `#1303`) **only** when `Ubuntu-ZCode` is running and `ZCode.exe` is not running;
  - Writes sanitized drift status to `%LOCALAPPDATA%\HarnessFoundry\last-sentinel.json`.

### 3. DSH `dsh-hooks-bridge` In-Process Non-RE Fast-Path (`643×` Measured Speedup)
- Wrap `tools/pre-execute` inside user-owned `%USERPROFILE%\.dsh\plugins\dsh-hooks-bridge\index.mjs` (upgrade-safe, outside DSH app dir) to perform the exact `WALK_UP=6` `ledger.jsonl` / `.re/ledger.jsonl` check in Node.js in-process before spawning `cmd.exe + python.exe`.
- Measured 100-run non-RE latency dropped from **`263.5 ms` → `0.41 ms` P50 (`0.63 ms` P95, `643×` faster)** while preserving **100% unmodified delegation** whenever `ledger.jsonl` exists, `ghidra/ENABLE` is set, or `cwd` is unknown (fail-safe).

### 4. Isolated Evaluation Verdict (`C4`): Keep Antigravity Multi-Window SSH + Keep Codex `elevated` (MXC-Ready)
- **Antigravity `2.42.0` Native WSL (`--wsl-distro` / `ANTIGRAVITY_WSL_DISTRO`)**:
  - Verified from `app.asar` that `--wsl-distro` uses `wsl.exe -d <distro> --exec sh -c` (compatible with `automount=false, interop=false` and zero `sshd`), **but** operates as an **app-wide startup mode** (`WSL_STATE_FILE`) rather than simultaneous multi-window `This Computer` + `SSH: wsl-ubuntu26`, and still uses single-stream Electron `fetch()` for the `267.5 MiB` server unless `ANTIGRAVITY_WSL_LS_PATH` or pre-warming is used.
  - **Decision**: Keep `Connect over SSH (wsl-ubuntu26)` for simultaneous Windows + WSL2 dual-track ergonomics, automated by `scripts/sentinel.py` pre-warming; document `--wsl-distro` + `ANTIGRAVITY_WSL_LS_PATH` as a valid single-track option for WSL-only setups.
- **Codex `0.179.0-alpha.5.1` (`26.1215.5372.0`) MXC vs `elevated` on Win11 `26100.9711`**:
  - OS build `26100.9711` satisfies the `26100.9278+` MXC threshold, and our new `C:\Program Files\` ACE template already grants `ALL APPLICATION PACKAGES:(OI)(CI)RX` + `ALL RESTRICTED APPLICATION PACKAGES:(OI)(CI)RX`.
  - **Decision**: Retain verified stable `[windows] sandbox = "elevated"` without disruptive live switching; workstation is now 100% MXC-ready for a future controlled A/B experiment.

---

## Consequences
- Eliminates the inherited write-ACL sandbox escape vector (`R-01`) across all 5 shared tool/runtime directories and `D:\.uv-cache`.
- Removes `D:\` drive-root from Machine PATH cleanly by relocating Node 24.19 to hardened `D:\Tools\node24` while preserving `D:\python.exe`/`D:\pythonw.exe` for existing scheduled tasks and DSH hooks.
- Cuts DSH non-RE hook latency by `643×` and eliminates manual Antigravity post-update timeout rescues via background sentinel pre-warming.
