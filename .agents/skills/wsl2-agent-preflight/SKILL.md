---
name: wsl2-agent-preflight
description: >-
  Run a zero-write, zero-credential-leak passive preflight audit inside a WSL2
  Linux distribution before optimizing AI coding agents on WSL2/Linux. Checks
  /etc/wsl.conf Windows PATH pollution, ext4 vs /mnt 9P traps, bubblewrap (bwrap)
  unprivileged sandbox readiness, inotify limits, rg/fd/jq/sqlite3/uv toolchain,
  and Git UTF-8/cache hygiene. Use when auditing or setting up WSL2 for AI agents.
license: MIT
compatibility: WSL2 Linux distributions (Ubuntu/Debian/etc.) with bash. Read-only; requires no root privileges and no network access.
metadata:
  author: EarthSeek
  version: "1.0"
---

# WSL2 AI Agent Foundation Preflight Audit

Perform a strictly read-only diagnostic of a WSL2 Linux environment to catch the highest-impact AI agent bottlenecks (Windows `/mnt/` PATH pollution, 9P filesystem placement, Ubuntu `fdfind` naming trap, `bwrap` sandbox readiness, `inotify` limits, and Git/UTF-8 settings).

## Hard Safety Rules

1. **Zero writes during preflight**: Do not modify `/etc/wsl.conf`, `/etc/sysctl.d/`, `~/.bashrc`, `.wslconfig`, or install packages until the user reviews the findings.
2. **Zero credential leakage**: Never run `git config --global --list` or dump raw environment variables (`env`/`printenv`). Redact home usernames when sharing reports.
3. **Respect distro isolation**: Do not mutate Harness-managed distros (e.g., `Ubuntu-ZCode`) or blindly enable `autoMemoryReclaim=gradual` when `systemd=true` (known `WSL#10675` deadlock risk).

## Workflow

### Step 1: Run the Passive Linux Preflight Script

Run the bundled read-only script inside the target WSL2 distribution (either directly inside WSL2 or via `wsl.exe -d <distro> -- bash <skill-dir>/scripts/wsl2-preflight.sh` with LF line endings):

```bash
bash "<skill-dir>/scripts/wsl2-preflight.sh"
```

### Step 2: Interpret Findings Against Verified Rules

1. **Windows PATH Interop Pollution (`/mnt/` entries)**:
   - If `PATH_MNT_WIN_ENTRIES > 0`, missing-command lookup suffers severe 9P stalls (measured **31.6× slower**: `247.8 ms` vs `7.85 ms` with 35 `/mnt/` entries) and Windows binaries (`/mnt/c/.../claude`, `dsh`, `npm`) can shadow Linux tools.
   - Recommend `[interop] appendWindowsPath=false` in `/etc/wsl.conf` for dedicated AI dev distros (note: bare `code .` or Windows `.exe` calls will require explicit paths or aliases afterward).
2. **Filesystem Boundary (`ext4` vs `/mnt/<drive>` 9P)**:
   - Active repos and virtualenvs MUST stay on Linux `ext4` (`/home/<user>/projects` or `~/repos`), never `/mnt/c` or `/mnt/d` (measured **42× slower `fd`** and **106× slower `rg`** across 9P on 4,050 files).
   - For bulk Windows↔WSL2 transfers, prefer Git / `git bundle` or single-stream `tar` piping over `cp -a` across `/mnt/`.
3. **Sandbox & Watchers (`bwrap`, `socat`, `inotify`)**:
   - Verify `BWRAP_SMOKE=OK` and `socat` installed (required for native Linux agent sandboxing; adds only ~12 ms overhead on WSL2).
   - Verify `fs.inotify.max_user_watches >= 524288` and `fs.inotify.max_user_instances >= 512` (Ubuntu defaults `128` instances, which concurrent agent watchers can exhaust).
4. **Core CLI & Config Hygiene**:
   - Missing `rg`, `fd` (note Ubuntu `apt install fd-find` installs `fdfind` — symlink `/usr/local/bin/fd -> /usr/bin/fdfind`), `jq`, `sqlite3`, or `uv` → install via `apt` / official installer.
   - Ensure `~/.ripgreprc` (`--max-columns=150`, `--max-columns-preview`, `--smart-case`) + `RIPGREP_CONFIG_PATH` + `PYTHONUTF8=1`.
   - Ensure Git global `core.untrackedCache=true` and `core.quotepath=false`.

### Step 3: Output a Minimal Action Plan

Summarize:
1. **Already Healthy (Skip)**
2. **Recommended Reversible Fixes** (with backup & exact rollback commands)
3. **Optional Isolation Trade-offs** (e.g., `appendWindowsPath=false`, `.wslconfig` memory/swap matched to host RAM)
