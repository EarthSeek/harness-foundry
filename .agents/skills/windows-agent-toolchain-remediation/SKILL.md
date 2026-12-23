---
name: windows-agent-toolchain-remediation
description: >-
  Audit and safely remediate Windows multi-Harness AI coding agent toolchain,
  PATH, WinGet per-user ACL, broken Python/pip stubs, WorkBuddy skillOverrides,
  and cross-Harness security boundary issues across OpenCode, DSH, WorkBuddy,
  Codex, Antigravity, and ZCode. Use when tools fail inside Codex sandbox,
  uv/pip/python3 report broken stubs, WorkBuddy hides mounted skills, or host
  PATH diverges from Machine+User PATH.
license: MIT
compatibility: Windows 10/11 (PowerShell 5.1 / PowerShell 7+, including ConstrainedLanguage sandbox). Audit is strictly zero-write; apply requires explicit -Approve and backs up targets first.
metadata:
  author: EarthSeek
  version: "2.0"
---

# Windows Multi-Harness Toolchain Remediation

Diagnose and fix root causes across four layers — **rules**, **runtime/PATH**, **sandbox/ACL**, and **host config** — without weakening security boundaries or leaking credentials.

## Hard Safety Rules (Non-Negotiable)

1. **Audit first, write never by default**: `scripts/audit.ps1` is strictly read-only and outputs `ConstrainedLanguage`-safe `k=v` lines. `scripts/apply.ps1` is Dry-Run unless `-Approve` is passed.
2. **Backup + rollback before every write**: Back up every modified file to `<BackupDir>\<filename>.<timestamp>.bak` and record exact verification output and rollback commands.
3. **Zero credential leakage**: Never print tokens, API keys, `auth.json`, cookies, or proxy URLs. Security checks emit presence booleans only.
4. **Never weaken host security or mutate protected components**:
   - Do **not** disable Windows Defender, downgrade OS sandboxes, uninstall Windows PowerShell 5.1, or hijack `powershell.exe`.
   - Do **not** delete WinGet original packages (mirror binaries instead and track version drift).
   - Do **not** delete/overwrite existing user prompt/instruction files or silently disable/bypass user-configured Harness hooks.
   - Do **not** claim unverified Harnesses (such as GUI-only ZCode) are verified.

## Workflow

### Step 1: Run Zero-Write Dual-View Audit

Works from **any** working directory and inside Codex `ConstrainedLanguage` sandbox:

```powershell
powershell.exe -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "<skill-dir>/scripts/audit.ps1"
```

Optional parameters: `-ToolsDir 'C:\Tools\bin'`, `-RipgrepConfigPath 'C:\ProgramData\ripgrep\ripgreprc'`, `-StrictExit` (returns exit code `2` when `findings_count > 0`).

### Step 2: Triage Findings (Evidence-Graded)

| Finding Code | Root Cause & Evidence | Remediation Path (Confirm Directional Choices First) |
|---|---|---|
| `WORKBUDDY_SKILL_OVERRIDES` | `[实测/C]` `~/.workbuddy/settings.json` sets `skillOverrides: user-invocable-only`, hiding mounted skills from the model | Backup `settings.json` → remove only unintended override keys → restart WorkBuddy & verify natural-language trigger (check `.skill-list-cache.json` only if stale) |
| `PYTHON_BROKEN_STUBS` | `[实测/C]` Broken `Scripts\python3.exe` (exit 106 missing `pyvenv.cfg`) / `Scripts\pip.exe` (`No module named pip`) break `uv python list` and `pip` | Confirm strategy with user first: quarantine/move broken stubs to backup (recommended when using `uv`), repair `pyvenv.cfg`, or adjust `Scripts` PATH precedence |
| `WINGET_PER_USER_ACL` | `[实测/A+B]` WinGet per-user `%LOCALAPPDATA%\Microsoft\WinGet\Packages\` (`rg`/`fd`/`uv`) is unreadable to `CodexSandboxUsers` (`CommandNotFoundException` in Codex sandbox) | **[Opt-in only when Codex sandbox cannot read tools — NOT a default step]** Mirror binaries into a machine-readable directory (`C:\Tools\bin`) using **non-inheriting explicit ACLs** (`/inheritance:r` + `SYSTEM/Admins:F` + `Users/CodexSandboxUsers/ALL APPLICATION PACKAGES:RX`, **ZERO `Authenticated Users` write!**) + `C:\ProgramData\ripgrep\ripgreprc` + `jq` |
| `ACL_NON_ADMIN_WRITABLE` | `[实测/A+C]` Directories under `C:\` / `D:\` / `C:\ProgramData` inherit `Authenticated Users:(M)/(F)` or `Users:(W)`, allowing sandboxed processes (`CodexSandboxUsers ⊂ Authenticated Users`) to overwrite shared binaries/runtimes | Break inheritance with `icacls /save` backup + explicit `C:\Program Files\` ACE template (`SYSTEM/Admins:F`, `Users/CodexSandboxUsers/ALL APPLICATION PACKAGES:RX`) + child `/reset /T /C`; verify with live **negative non-elevated write-refusal test** (`scripts/reconcile.py --mode verify`) |
| `TOOLS_MIRROR_DRIFT` | `[实测/C]` Mirrored tool in `ToolsDir` diverges from updated WinGet original | Run `-Action SyncToolMirror` (Dry-Run first, then `-Approve`) to resync hashes |
| `PATH_DRIVE_ROOT` | `[实测/C]` Drive root (e.g., `D:\`) sits directly in Machine/User PATH, mixing loose executables with Harness shims | Confirm before touching PATH: keep dual-view diagnostics only, or relocate root executables cleanly with full rollback |
| `BASH_WSL_FIRST` | `[实测/A+C]` `where.exe bash` resolves `C:\Windows\System32\bash.exe` (WSL launcher; Access Denied in Codex sandbox) before Git Bash | Use explicit full paths or `CLAUDE_CODE_GIT_BASH_PATH`; ask before altering Machine/User PATH |
| `HARNESS_BOUNDARY_GAP` | `[实测+静态/A+C]` Harnesses differ drastically in sandbox/shim/token exposure | Consult [`references/cross-harness-security-boundaries.md`](references/cross-harness-security-boundaries.md); ask before changing DSH permission mode, DSH rule layer, or WorkBuddy host tokens |

### Step 3: Dry-Run Then Controlled Apply

Always preview first (zero writes, shows whether UAC elevation is needed):

```powershell
powershell.exe -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "<skill-dir>/scripts/apply.ps1" -Action WorkBuddySkillOverrides
```

Only after user approval (and UAC elevation if `requires_admin=true`), pass `-Approve` and an explicit `-BackupDir`:

```powershell
powershell.exe -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "<skill-dir>/scripts/apply.ps1" -Action MachineToolMirror -ToolsDir "C:\Tools\bin" -BackupDir "<backup-dir>" -Approve
```

Supported `-Action` values:
- `WorkBuddySkillOverrides` (user-level, no UAC)
- `MachineToolMirror` (**opt-in only when Codex sandbox cannot read tools; not a default step** — mirrors `rg`/`fd`/`uv`/`jq` from WinGet/PATH into `-ToolsDir`, sets RX ACL for `BUILTIN\Users` and `CodexSandboxUsers` if present, preserves WinGet originals; UAC required for `C:\Tools\bin`)
- `RipgrepConfig` (creates/copies machine-readable `ripgreprc` with `Users` + `CodexSandboxUsers` RX ACL; optional `-SetUserRipgrepConfigPath`; UAC required for `C:\ProgramData\...`)
- `SyncToolMirror` (re-syncs already-mirrored tools whose hash drifted after `winget upgrade`)

### Step 4: Declarative Desired-State Verification & Zero-Wakeup Self-Healing

When running inside the `EarthSeek/harness-foundry` repository, prefer the declarative reconciler & sentinel to eliminate manual drift checks:
- **Plan + Negative Write-Refusal Verify**: `python -B -X utf8 scripts/reconcile.py --mode verify` (verifies zero non-admin write ACEs, live `PermissionError` write refusal on protected tool dirs, WinGet SHA-256 sync, DSH permission hygiene, OpenCode CLI/shell config, and `.wslconfig`).
- **Zero-Wakeup Sentinel (`extras/wsl-agy`)**: `python -B -X utf8 extras/wsl-agy/sentinel.py --once` (auto-prewarms Antigravity WSL server only on version bump, reclaims idle ZCode WSL daemon RAM when GUI is closed, and records drift status without waking stopped WSL distros).

Never mark a fix complete just because a file exists. Verify live behavior per affected Harness:
1. **WorkBuddy**: Restart desktop app → verify skills appear in a new session and trigger via natural language.
2. **Codex**: Run `rg --version`, `fd --version`, `uv --version`, `jq --version`, and `gh api repos/cli/cli --jq .full_name` (GUI network allow) inside sandbox, plus verify writing to `C:\Tools\bin` returns Access Denied.
3. **OpenCode / DSH / Antigravity**: Re-run `scripts/audit.ps1` and verify `findings_count` drops and `acl_non_admin_writable=false`.
4. **ZCode**: Keep explicitly labeled `未验证` (GUI-only) unless interactively tested by the user.

## References

- Cross-Harness security boundaries, boolean capability matrix, and task-routing policy: [`references/cross-harness-security-boundaries.md`](references/cross-harness-security-boundaries.md)
