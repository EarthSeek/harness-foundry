# ADR-008: Declarative Desired-State Reconciliation, Additive-ACL Hardening, In-Process Hook Fast-Path Pattern & Antigravity 2.42+ / Codex MXC Evaluation

- **Date**: 2026-12-20
- **Status**: Accepted (`v2.0.0`, generalized in `v2.0.2`); **Partially superseded by [`ADR-011`](./ADR-011-batch-b1-repository-pruning-and-extras-split.md) (2026-12-23)**
- **Superseded parts (`ADR-011`)**:
  - `sentinel.py` and `wsl_agy_prewarm.py` moved out of core `scripts/` into `extras/wsl-agy/` (with a thin zero-write compatibility forwarder kept at `scripts/sentinel.py` while existing `HarnessFoundry-Sentinel` scheduled tasks reference the old path).
  - `C:\Tools\bin` mirroring and `/inheritance:r` ACL hardening remain supported, but are explicitly classified as **opt-in only when Codex sandbox cannot read tools** (not a default workstation step).
  - Core declarative reconciler (`scripts/reconcile.py`), `spec/desired-state.json`, ACL safety invariants, and the `C4` evaluation verdict remain in full force.
- **Context**: Cross-Harness read-only audits (`2026-12-19`) surfaced four structural gaps that manual runbooks cannot sustainably close:
  1. **Windows NTFS Additive-ACL Trap (`R-01`)**: Running `icacls /grant Users:RX CodexSandboxUsers:RX` on folders under `C:\`, a secondary drive (e.g., `D:\`), or `C:\ProgramData` leaves inherited `Authenticated Users:(I)(M)/(F)` and `Users:(WD,AD)` ACEs intact. Because `CodexSandboxOffline/Online ∈ CodexSandboxUsers ⊂ Authenticated Users`, sandboxed processes still held write/modify rights over mirrored `rg.exe`/`fd.exe`/`uv.exe`/`jq.exe` and shared language runtimes.
  2. **Manual Drift & Duplication Tax**: Three overlapping audit scripts (`audit.py`, `preflight.ps1`, `audit.ps1`) and manual maintenance tasks (mirror sync after `winget upgrade`, 15-minute post-update Antigravity WSL pre-warming, idle ZCode WSL RAM bloat) imposed recurring human toil.
  3. **Custom PreToolUse Hook Spawn Tax (`~260 ms/call`)**: External PreToolUse hooks that spawn a shell wrapper + Python interpreter (`cmd.exe /c ... → python.exe`) on every `pwsh`/`bash`/`write`/`edit` tool call add severe cumulative latency even in workspaces where no hook trigger marker exists.
  4. **Platform Evolution (`Win11 26100.9711` & `Antigravity 2.42.0`)**: Modern Windows 11 24H2 builds satisfy the `26100.9278+` Codex MXC threshold, and `Antigravity 2.42.0` introduced a native `--wsl-distro` startup switch alongside `ANTIGRAVITY_WSL_LS_PATH`.

---

## Decisions

### 1. Hardened Explicit `C:\Program Files\` ACL Template + Negative Write-Refusal Gate
- All shared read-only tool/runtime directories (`C:\Tools`, `C:\ProgramData\ripgrep`, plus auto-discovered Python/Git/Node roots outside `%USERPROFILE%`) **must break inheritance (`/inheritance:r`)** and apply an explicit ACE set matching Windows `C:\Program Files\` defaults:
  - `NT AUTHORITY\SYSTEM:(OI)(CI)F`
  - `BUILTIN\Administrators:(OI)(CI)F`
  - `BUILTIN\Users:(OI)(CI)RX`
  - `CodexSandboxUsers:(OI)(CI)RX` (when present)
  - `ALL APPLICATION PACKAGES:(OI)(CI)RX` + `ALL RESTRICTED APPLICATION PACKAGES:(OI)(CI)RX` (AppContainer / MXC future-proof)
  - **ZERO `Authenticated Users` write/modify/full-control ACEs**; children reset via `/reset /T /C` (never `/reset` on the root directory itself).
- Per-user mutable caches (`UV_CACHE_DIR`) break inheritance and allow **only** `SYSTEM`, `Administrators`, and the owning desktop user SID (`F`) — preventing cross-user/sandbox wheel cache poisoning while preserving zero-friction `uv` writes.
- Verification requires **both** static `icacls` negative-write assertions (`acl_non_admin_writable=false`) **and** a live non-elevated write-refusal probe (`PermissionError` / Access Denied).

### 2. Declarative Desired-State Spec (`spec/desired-state.json`) + Reconciler (`scripts/reconcile.py`) + Zero-Wakeup Sentinel (`scripts/sentinel.py`)
- Consolidate workstation invariants into a single portable, schema-validated manifest (`spec/desired-state.json` + `schemas/desired-state.schema.json`) using `auto:*` runtime discovery tokens.
- `scripts/reconcile.py` provides `--mode plan` (read-only diff), `--mode verify` (absolute-path behavioral checks + exclusive negative write-refusal), and `--mode apply-user --approve` (backup-first section-aware INI/JSON self-healing with read-back verification).
- `scripts/sentinel.py` is **strictly read-only dry-run by default** (`--once` writes zero files and wakes zero WSL distros); active automation requires explicit `--write-state`, `--allow-prewarm`, and `--allow-zcode-reap` flags:
  - Triggers 20-stream `scripts/wsl_agy_prewarm.py` **only** when local Antigravity `app.asar` version changes and the target distro is already running (unless `--allow-cold-start` is passed);
  - Reclaims idle ZCode WSL daemon RAM (`zcode stop --json`, `#1303`) **only** when WSL running-list query succeeds, the distro is running, and `tasklist` confirms `ZCode.exe` is stopped;
  - Writes sanitized drift status to `%LOCALAPPDATA%\HarnessFoundry\last-sentinel.json` only when `--write-state` is enabled.
- `.wslconfig` rules strictly respect Microsoft INI sections (`[wsl2]` for `localhostForwarding=false`; `[experimental]` for opt-in workload-dependent `autoMemoryReclaim=gradual` and `sparseVhd=true`).

### 3. Universal Pattern: In-Process Early-Exit Fast-Path for Custom PreToolUse Hooks
- When users run custom PreToolUse policy hooks on Windows, spawning `cmd.exe → python.exe` per tool call incurs `~260 ms` P50 process-spawn overhead even in directories where the hook's target marker file is absent.
- Performing an in-process parent-directory marker check inside the Harness's JS/Node hook bridge before spawning external interpreters reduces non-matching overhead from `~263 ms` to `<1 ms` (`>600×` faster in reference measurement) while preserving **100% unmodified fail-safe delegation** whenever the marker, override env var, or unknown `cwd` is encountered.

### 4. Isolated Evaluation Verdict (`C4`): Keep Antigravity Multi-Window SSH + Keep Codex `elevated` (MXC-Ready)
- **Antigravity `2.42.0` Native WSL (`--wsl-distro` / `ANTIGRAVITY_WSL_DISTRO`)**:
  - Verified from `app.asar` that `--wsl-distro` uses `wsl.exe -d <distro> --exec sh -c` (compatible with `automount=false, interop=false` and zero `sshd`), **but** operates as an **app-wide startup mode** (`WSL_STATE_FILE`) rather than simultaneous multi-window `This Computer` + `SSH Remote`, and still uses single-stream Electron `fetch()` for the `267.5 MiB` server unless `ANTIGRAVITY_WSL_LS_PATH` or pre-warming is used.
  - **Decision**: Keep `Connect over SSH` for simultaneous Windows + WSL2 dual-track ergonomics, automated by `scripts/sentinel.py` pre-warming; document `--wsl-distro` + `ANTIGRAVITY_WSL_LS_PATH` as a valid single-track option for WSL-only setups.
- **Codex `0.179.0-alpha.5.1` MXC vs `elevated` on Win11 `26100.9711+`**:
  - OS builds `>=26100.9278` satisfy the Codex MXC threshold, and our `C:\Program Files\` ACE template already grants `ALL APPLICATION PACKAGES:(OI)(CI)RX` + `ALL RESTRICTED APPLICATION PACKAGES:(OI)(CI)RX`.
  - **Decision**: Retain verified stable `[windows] sandbox = "elevated"` by default until users opt into controlled MXC A/B testing; shared tool paths are already 100% MXC-ready.

---

## Consequences
- Eliminates the inherited write-ACL sandbox escape vector (`R-01`) across all shared tool/runtime directories and `UV_CACHE_DIR`.
- Eliminates drive-root entries (e.g., `D:\`) from Machine/User PATH cleanly by relocating runtimes into dedicated hardened subdirectories.
- Eliminates recurring manual Antigravity post-update SSH timeout rescues via background zero-wakeup sentinel pre-warming.
