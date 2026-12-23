---
name: windows-wsl-dual-track-routing
description: >-
  Guide Windows + WSL2 dual-track execution routing for AI coding agents while
  preserving native Windows desktop GUI experiences, strong distro isolation
  (automount=false, interop=false), and zero-wakeup CC Switch usage tracking.
  Covers Windows NTFS vs WSL2 ext4 vs 9P decision rules, per-Harness GUI+WSL2
  backend selection (Antigravity Connect over SSH with loopback ProxyCommand
  and Ubuntu ssh.socket masking, ZCode WSL Remote, Codex Windows Native
  boundary, DSH dsh web, WorkBuddy), and WAL-safe SQLite/JSONL cross-OS usage
  mirroring. Use when choosing Windows vs WSL2 for a project, configuring GUI +
  WSL2 backends, or wiring CC Switch usage tracking across WSL2 distros.
license: MIT
compatibility: Windows 11 + WSL2 with Windows OpenSSH (ssh.exe), Python 3, and any of Antigravity, ZCode, Codex, DeepSeek Harness, Claude Code, WorkBuddy, or OpenCode (Windows-native / standalone WSL2 CLI).
metadata:
  author: EarthSeek
  version: "1.1"
---

# Windows + WSL2 Dual-Track Execution Routing

Preserve native Windows desktop GUI ergonomics while routing POSIX-heavy workloads to isolated WSL2 `ext4` backends—without degrading to `wsl.exe` wrapper loops, crossing 9P slow paths, or breaking CC Switch usage tracking.

## Hard Safety Rules

1. **Never cross the 9P filesystem boundary for active repos or sandboxes**:
   - Do not place active Linux repos/venvs on `/mnt/<drive>` (measured **42× slower `fd`** and **106× slower `rg`** vs `ext4`).
   - Do not open `\\wsl.localhost\...` inside Windows-native agent sandboxes (known Codex `#35380` sandbox poisoning).
2. **Never open WSL2 SQLite databases over `\\wsl.localhost` from Windows** (`cc-switch#8205` WAL lock corruption) and **never wake stopped distros on periodic usage polls** (`cc-switch#6975`).
3. **Never expose WSL2 `sshd` on `0.0.0.0:22` or enable password/root SSH login**: always bind `127.0.0.1:<custom-port>` for a dedicated non-root user with key-only auth.
4. **Never compromise model tier, reasoning effort, or OS sandboxing** as a workaround.

## 1. Execution Track Selection Matrix

| Workload Profile | Recommended Track | Measured Basis & Transfer Rule |
|---|---|---|
| Windows GUI/Office automation, `.NET`/WinUI/MSIX/MSVC, browser-in-app workflows, lightweight repos/docs | **Windows Native NTFS** (`PS 7.6.10 LTS MSI` + `rg`/`fd`/`uv` same-volume cache) | `fd 120 ms` / `rg 479 ms` on 4,050 files; direct access to Windows desktop apps, clipboard, and `computer-use` |
| Large repos, high-frequency search/test/build loops, Python/ML workloads, POSIX scripts, multi-worktree concurrency, heavy sandboxed runs | **WSL2 Native `ext4`** (`/home/<user>/projects`, `bwrap` / Linux userns, `0` `/mnt/` PATH entries) | `ext4` is **7.2×–10.3× faster** than Win NTFS (`fd 16.6 ms`, `rg 46.5 ms`), `/bin/bash -c` is `5.0 ms`, `bwrap` adds only `+11.9 ms` |
| Bulk file transfer between Windows and WSL2 | **Single-stream `git bundle` or `tar` pipe** | 4,050 files: `tar.exe -cf - ... \| wsl -- tar -xf -` takes `21.7 s` vs `>3 min` stalled `cp -a` over `/mnt/` |

## 2. Per-Harness Windows GUI + WSL2 Backend Routing

| Harness | Official GUI + WSL2 Backend | Works with `automount=false, interop=false`? | Recommended Dual-Track Role |
|---|---|---|---|
| **Google Antigravity** (`v2.33.0+`) | Built-in **Connect over SSH** (`ssh -T -D 127.0.0.1:<socks> -- <host> sh -s`, installs `~/.antigravity-hub-server/`) | **Yes (100%)** — pure loopback TCP | **Primary GUI + WSL2 track**: multi-window parallel switching (`This Computer` vs `SSH: <host>`), unlocks Linux namespace sandbox + `Auto` mode without Win11 OS update; keep Windows window for built-in browser/media |
| **ZCode** (`v4.1+`) | Built-in **Remote Development → WSL** (`wsl.exe` stdio/IPC, no `sshd` needed) | **Yes (100%)** | Use dedicated isolated WSL distro with Linux `rg`/`fd`/`jq`/`sqlite3`; reclaim idle daemon RAM (`#1303`) via `wsl -d <Distro> -u <user> --exec bash -lc '~/.zcode/server/bin/zcode stop --json'` |
| **DeepSeek Harness** (`0.2.2+` / `0.14+`) | WSL2 native **`dsh web`** accessed via Windows browser on `127.0.0.1` | **Yes (100%)** | Use Windows track with `DSH_PERMISSION_MODE=workspace-write` + `PS 7.6.10 MSI`; spin up WSL `dsh web` for heavy POSIX/bwrap repos |
| **OpenAI Codex** (Desktop `26.x`) | Global WSL toggle (requires restart; mounts `/mnt/c/.../.codex` by default) | **No** — conflicts with `automount=false` and hits `#26149`/`#26766` 91–177s 9P plugin scans | **Stay on Windows Native track** (`PS 7.6.10 LTS MSI` + `elevated` sandbox + `computer-use` + native CC Switch); re-evaluate only after upstream splits `CODEX_HOME` runtime cache (`#26985`) |
| **Claude Code** | Isolated WSL2 Linux CLI track (Claude Desktop WSL lacks plugins/terminal) | **Yes** | Keep existing isolated WSL2 distro + static Windows preflight intact |
| **WorkBuddy** (`5.12+`) | No official Desktop WSL2 backend | N/A | Dedicated Windows Native desktop/Office track |

## 3. Hardened Antigravity `Connect over SSH` → WSL2 Recipe

Apply these verified steps to avoid the two most common Ubuntu + WSL2 SSH failures:

1. **Create a non-root user & harden `/etc/wsl.conf`**:
   - Create an unprivileged user (e.g., `dev`, UID `1000`, locked password, no `sudo`).
   - Set `[boot] systemd=true`, `[user] default=dev`, `[automount] enabled=false`, `mountFsTab=false`, `[interop] enabled=false`, `appendWindowsPath=false`, then reload with `wsl --terminate <Distro>`.
   - Verify `bwrap --ro-bind / / --dev /dev --proc /proc -- /bin/true` and `unshare --user --map-root-user --mount --pid --fork /bin/true` succeed as `dev`.
2. **Fix the Ubuntu 24.04/26.04 `ssh.socket` trap**:
   - Ubuntu's default `ssh.socket` listens on `0.0.0.0:22` and **ignores** `Port` / `ListenAddress` in `sshd_config`.
   - Write `/etc/ssh/sshd_config.d/99-antigravity-wsl.conf` with `Port 2224`, `ListenAddress 127.0.0.1`, `AddressFamily inet`, `PermitRootLogin no`, `PasswordAuthentication no`, `KbdInteractiveAuthentication no`, `PubkeyAuthentication yes`, `AllowUsers dev`, **`AllowTcpForwarding yes`** (required for `-D` SOCKS5), `X11Forwarding no`, `PrintMotd no`.
   - Run `systemctl disable --now ssh.socket && systemctl mask ssh.socket && systemctl enable --now ssh.service` and confirm `ss -tln` shows **only** `127.0.0.1:2224`.
3. **Fix the WSL2 idle-timeout cold-boot trap (`ProxyCommand`)**:
   - WSL2 terminates idle distros after ~8s, causing plain `ssh 127.0.0.1 -p 2224` to fail with `Connection refused`.
   - Install `/usr/local/bin/wsl-ssh-proxy` (`0755`) inside WSL2: wait up to 8s (`0.2s` steps) for `127.0.0.1:2224` to accept TCP, then `exec /usr/bin/socat STDIO TCP:127.0.0.1:2224`.
   - In Windows `%USERPROFILE%\.ssh\config` (UTF-8 without BOM, LF, ACL locked to current user + SYSTEM), define a dedicated host alias using a dedicated ed25519 key (`IdentityFile`, `IdentitiesOnly yes`, `ForwardAgent no`, `ForwardX11 no`, `StrictHostKeyChecking accept-new`) and:
     ```sshconfig
     ProxyCommand C:\Windows\System32\wsl.exe -d <Distro> -u dev -- /usr/local/bin/wsl-ssh-proxy
     ```
   - Cold boot wakes WSL2 automatically (`~5 s`), warm connects take `<500 ms`, and WSL2 still drops back to `0 MB` RAM when idle.
4. **Keep `~/.bashrc` silent for non-interactive shells**:
   - Guard interactive prompts/slow init with `case $- in *i*) ;; *) return ;; esac` and skip heavy prompt hooks when `ANTIGRAVITY_RESOLVING_ENVIRONMENT=1`.
   - Smoke-test from Windows with `ssh -T -D 127.0.0.1:18926 -- <alias> sh -s` before opening in Antigravity (`Ctrl+Shift+P → Connect to SSH Host…`).
5. **Respect Antigravity Linux Namespace Sandbox mount boundaries (live-verified)**:
   - Antigravity's Linux sandbox replaces `$HOME` with a selective `tmpfs` (hiding `~/.ssh`, `.env`, and `~/.gemini/antigravity/conversations/`), so **`~/.ripgreprc` is NOT mounted inside the sandbox** (causing bare `rg` to emit `os error 2` and drop `--max-columns=150 --smart-case`). Store shared ripgrep options in **`/etc/ripgreprc`** (`0644`) and export `RIPGREP_CONFIG_PATH="/etc/ripgreprc"` in `/etc/profile.d/` and `~/.bashrc` so `rg` works cleanly both inside and outside the sandbox.
   - Similarly, the sandbox mounts `SKILL.md` but does not automatically bind-mount auxiliary `scripts/` directories under `~/.agents/skills/<name>/`; host-level diagnostics (such as `wsl2-preflight.sh`) intentionally run outside the sandbox.
   - In WSL2 distros, deploy only Linux/dual-track skills (`wsl2-agent-preflight`, `windows-wsl-dual-track-routing`) into `~/.agents/skills/` and symlink them into `~/.gemini/config/skills/`; keep Windows-only PowerShell skills (`windows-agent-preflight`) on Windows.
6. **Prevent WSL2 `wslrelay.exe` OAuth Loopback Collisions & Recurring Post-Update `storage.googleapis.com` Timeouts (live-verified on Antigravity `2.38.0` & `2.42.0`)**:
   - **Disable `localhostForwarding` when using SSH OAuth Relay**: Google Drive / Docs (`gdrive` / `gdocs`) plugins use loopback OAuth redirects (`http://127.0.0.1:<port>`). With default WSL2 `localhostForwarding=true`, `wslrelay.exe` immediately grabs the same port on Windows the moment remote `language_server` binds it inside Linux, causing Antigravity Desktop's SSH OAuth forwarder to fail with `listen EADDRINUSE: address already in use 127.0.0.1:<port>` (Notion MCP is unaffected because it uses hosted `https://antigravity.google/oauth-callback`). Setting **`localhostForwarding=false`** in `%USERPROFILE%\.wslconfig` (`[wsl2]`) + `wsl --shutdown` permanently eliminates this collision without breaking `ProxyCommand + socat` SSH (`cold boot ~7.3 s`).
   - **Recurring post-update timeout root cause (`2.38.0 → 2.42.0` confirmed)**: Every Antigravity Desktop version bump requires an exact-version remote binary at `~/.antigravity-hub-server/bin/<version>-x64/language_server` (`230.7 MiB` in `2.38.0` → **`267.52 MiB`** in `2.42.0`), while Antigravity enforces `REMOTE_UPLOAD_TIMEOUT_SEC = 15 * 60` (`900 s`). Whenever single-stream `storage.googleapis.com` throughput drops below **`~0.30 MiB/s`** (observed `0.09–0.20 MiB/s`), SSH connects cleanly in `<10 s` (`Checking… → Downloading…`) and then fails with `CONNECTION_FAILED: Timed out` exactly 15 minutes later (leaving an empty `<version>-x64/` directory). Note also that `>=2.40/2.42` resolves server URLs dynamically via `DEFAULT_UPDATER_BASE_URL/releases` (`execution_id`) rather than embedding a literal GCS URL in `app.asar`.
   - **One-command idempotent pre-warm after any Desktop update or pinned `plugin_bin/` install**: Run `python -B -X utf8 extras/wsl-agy/wsl_agy_prewarm.py --distro <Distro> --user dev --mode all` (supports both `<=2.38.x` and `>=2.40/2.42+` `/releases`, verifies exact `Content-Length`, ELF magic, `binaries.json` SHA-256, and handles UTF-16LE `wsl.exe` stderr safely).
   - **WSL `3.0.5` / Win11 `26100.9711+` stderr caveat**: After OS/WSL updates, `wsl.exe` may emit non-fatal UTF-16LE warnings on stderr (e.g., nested virtualization probe `ERROR_INVALID_DATA`). This does not break OpenSSH `ProxyCommand` stdout streams, but Windows Python scripts invoking `wsl.exe` must capture raw bytes (never `text=True`) and auto-detect UTF-16LE on stderr to avoid `UnicodeDecodeError`.
   - **Remote MCP / Plugin inheritance boundary**: SSH remote windows load customizations strictly from remote `~/.gemini/` (never auto-inheriting Windows plugins or OAuth). Install `Notion` and `Google Drive`/`Docs` officially in the remote Marketplace (OAuth relays cleanly over SSH to your Windows browser); built-in `search_web` works out-of-the-box via remote `language_server` outside the `bwrap` terminal sandbox. Note that Google's shared official `gdrive` OAuth project (`12,000 req/min` global quota) may occasionally emit transient `403 RATE_LIMIT_EXCEEDED` — retry after a few seconds rather than re-authenticating.

## 4. Zero-Wakeup CC Switch Usage Mirror Pattern

When mirroring WSL2 agent usage into Windows CC Switch (e.g., via a scheduled `sync_usage.py`):

1. **Zero-wakeup gate**: Query `wsl.exe --list --running --quiet` first; skip stopped distros on periodic ticks and only wake at most once daily (`--full`).
2. **WAL-safe SQLite extraction inside Linux**: Never open WSL `.db` files via `\\wsl.localhost`. Run `wsl.exe -d <Distro> -u <user> --exec python3 -` to open `file:<db>?mode=ro`, run `src.backup(tmp_dst)` + `PRAGMA journal_mode=DELETE` inside `/tmp`, stream bytes to stdout, verify `PRAGMA quick_check == "ok"` on Windows, and atomically `os.replace`. Ignore `mtime` changes on `0`-byte `-wal` files to keep sync cursors idempotent.
3. **Antigravity SSH + CC Switch `4.0.48` zero-collision mirror (live-verified real-directory rule)**:
   - CC Switch `4.0.48` has no `agyConfigDir` override, but natively scans `%USERPROFILE%\.gemini\{antigravity,antigravity-cli,antigravity-ide,antigravity-acp}` (requiring both `brain/<id>/.system_generated/logs/transcript_full.jsonl` and `conversations/<id>.db`), while Windows Antigravity Desktop App has `0` references to `antigravity-acp`.
   - **Critical Windows rule**: `%USERPROFILE%\.gemini\antigravity-acp` **MUST be a real directory (`0x10`), NOT an NTFS Junction (`0x410`)**—live testing proved CC Switch `4.0.48` silently skipped an NTFS Junction at `.gemini\antigravity-acp` across consecutive sync cycles, and immediately ingested all `14/14` remote steps + WAL-folded SQLite metadata on the first sync after switching `.gemini\antigravity-acp` to a real directory. Have `sync_usage.py` write directly to `%USERPROFILE%\.gemini\antigravity-acp\{brain,conversations}` and optionally create a reverse Junction `%USERPROFILE%\AI-Usage\Agy-WSL` → `%USERPROFILE%\.gemini\antigravity-acp` for centralized browsing. This leaves live Windows `.gemini\antigravity`, `.gemini\antigravity-ide` (IDE wizard check), and `.gemini\antigravity-cli` 100% untouched.
