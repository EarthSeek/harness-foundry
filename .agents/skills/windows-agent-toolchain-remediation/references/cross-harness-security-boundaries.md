# Cross-Harness Security Boundaries & Task Routing Reference

> Scope: Windows 11 multi-Harness AI coding agent workstation (`OpenCode`, `DeepSeek Harness (DSH)`, `WorkBuddy`, `Codex`, `Antigravity`, `ZCode`; `Claude Code` is tracked separately as static-only in `docs/harnesses/claude-code.md` because passive audits do not auto-launch interactive paid CLIs).
> Evidence grades: **[A]** official docs/source/release, **[B]** controlled benchmark, **[C]** reproducible single-host observation, **[未验证]** explicitly untested.
> Security note: This reference documents **boundary mechanics and boolean presence only** — never store or print credentials, API keys, or proxy tokens.

---

## 1. Boolean Capability & Boundary Matrix

| Harness | OS Sandbox | PATH / Runtime Shim | VFS Flag Present | Host-Injected Env Tokens | Effective Rule Injection Layer | Verification Scope & Grade |
|---|---|---|---|---|---|---|
| **Codex (Windows Native)** | `true` (`elevated` restricted user + `ConstrainedLanguage`; MXC requires Win11 `26100.9278+`) | `false` | `false` | `false` (auth isolated) | `~/.codex/AGENTS.md` + repo `AGENTS.md` | **已实测** `[A/B/C]` (headless + sandbox CLI; GUI network allow需用户现场点击) |
| **Antigravity (Windows Native)** | `false` on Win11 `<2026-08` (AppContainer requires `2026-08+`) | `false` | `false` | `false` (CSRF token only; plugins via OAuth vault) | Global rules + repo `AGENTS.md` (avoid duplicate `GEMINI.md`) | **已实测** `[A/C]` (`pwsh 7.6.10 Core` shell verified) |
| **Antigravity (WSL2 SSH Remote)** | `true` (Linux Namespace / `bwrap` default active without Win11 OS update) | `false` | `false` | `false` (OAuth isolated in remote plugin host) | Global rules + remote repo `AGENTS.md` | **已实测** `[A/B/C]` (`pallets/flask` 494/494 pytest + `/etc/ripgreprc`) |
| **DeepSeek Harness (DSH Desktop)** | `false` (no OS sandbox; unset `DSH_PERMISSION_MODE` or permissive profile/plugin layers can default to `danger-full-access`) | `true` (`%APPDATA%\dsh-desktop\harness\.desktop-bin` node/pnpm shims) | `false` | `false` (credentials in harness storage) | `%APPDATA%\dsh-desktop\harness\profiles\desktop\cordis.patch.yml` + repo `AGENTS.md` | **已实测 + 静态** `[A/C]` (Desktop `$DSH_HOME` differs from `~/.dsh`) |
| **WorkBuddy (Desktop)** | `partial` (file/command policy rules in `~/.workbuddy/settings.json`; `SANDBOX_SESSION_VFS_ENABLED=0` nominal) | `true` (bundled Python 3.13 + PortableGit 5.3.15) | `true` (nominal `0`) | `true` (host process injects `*_TOKEN` env vars; not persisted in `~/.workbuddy/*.json`) | Host settings + `~/.workbuddy/skills/` (`skillOverrides` can hide skills) | **已实测 + 静态** `[C]` (`enableModelOptimization=false` effect未隔离验证) |
| **OpenCode** | `false` (shell runs directly as desktop user) | `false` | `false` | `false` (depends on user shell env) | `~/.claude/CLAUDE.md` + repo `AGENTS.md` | **已实测** `[C]` |
| **ZCode (Windows GUI + WSL2)** | `unverified` | `unverified` | `unverified` | `unverified` | `~/.zcode/AGENTS.md` + `~/.zcode/skills/` (static only) | **`未验证`** (GUI-only, no headless CLI; do **not** assume parity) |

---

## 2. Key Architectural Pitfalls

1. **WinGet Per-User ACL vs Sandboxed Harnesses & Windows Additive-ACL Trap (`[A/B/C]`)**:
   - WinGet installs `rg`/`fd`/`uv`/`jq` under `%LOCALAPPDATA%\Microsoft\WinGet\Packages\`, whose ACL grants access only to `SYSTEM`, `Administrators`, and the installing user.
   - Under Codex `elevated` sandbox (`CodexSandboxUsers`), those executables fail with `CommandNotFoundException`, causing fallback to unbounded `git grep` (+752 KB stdout noise, +94% fresh input tokens in controlled AB-01 testing).
   - **Critical Additive-ACL Pitfall (`R-01`)**: Creating `C:\Tools\bin` under `C:\` or custom runtimes on a secondary drive (e.g., `D:\Python*`) and merely running `icacls /grant Users:RX CodexSandboxUsers:RX` leaves inherited `Authenticated Users:(I)(M)/(F)` intact! Because `CodexSandboxOffline/Online ∈ CodexSandboxUsers ⊂ Authenticated Users`, sandboxed processes can **overwrite** those binaries.
   - **Remediation**: Always break inheritance (`/inheritance:r`) and apply the `C:\Program Files\` explicit ACE template (`SYSTEM:F`, `Administrators:F`, `Users:RX`, `CodexSandboxUsers:RX`, `ALL APPLICATION PACKAGES:RX`, `ALL RESTRICTED APPLICATION PACKAGES:RX` — **zero `Authenticated Users` write**), reset children (`/reset /T /C`), isolate private caches (`UV_CACHE_DIR`) to owning user + `SYSTEM`/`Administrators` only, and prove closure via live negative write-refusal testing (`python -X utf8 scripts/reconcile.py --mode verify`).
2. **Host-Injected PATH Shims vs Persisted Registry PATH (`[C]`)**:
   - Harnesses like DSH Desktop (`.desktop-bin`) and WorkBuddy (bundled Python/PortableGit) prepend runtime shims to process `PATH`.
   - Diagnostic scripts that blindly overwrite `$env:Path` from `Machine + User` registry erase the Harness's real resolution. Always inspect **both** `host_tool_*` and `reg_tool_*`.
3. **DSH Desktop `$DSH_HOME` & Permission Precedence (`[C]`)**:
   - DSH Desktop uses `%APPDATA%\dsh-desktop\harness\` rather than `%USERPROFILE%\.dsh\`. Setting User-level `DSH_PERMISSION_MODE=workspace-write` alone may be overridden if custom Desktop profiles or third-party plugins force permissive modes — always audit active profile/plugin overrides alongside env vars.
4. **Bare `bash` Resolution (`[A/C]`)**:
   - `C:\Windows\System32\bash.exe` is the WSL launcher (often precedes Git Bash in `PATH` and returns Access Denied inside Codex Windows sandbox). Specify full paths (`<GitInstall>\bin\bash.exe` or `CLAUDE_CODE_GIT_BASH_PATH`) explicitly.

---

## 3. Recommended Task Routing Policy

| Workload Type | Recommended Harness(es) | Avoid / Caution |
|---|---|---|
| **Untrusted third-party repos / code audit** | **Codex (`elevated` sandbox)** or **Antigravity (`SSH` → WSL2 Linux Namespace sandbox)** | Avoid unsandboxed `danger-full-access` sessions (DSH default, OpenCode) |
| **Linux / Python / Node heavy builds & `pytest`** | **Antigravity (`SSH` → WSL2 `ext4`)** | Avoid Windows `/mnt/` 9P cross-FS execution (`42×–106×` slower) |
| **Windows native repo maintenance, Git/PS tooling** | **Antigravity (Windows Native)** or **Codex (Windows Native)** | Do not mount `\\wsl.localhost\...` inside Windows native sandbox sessions |
| **System-level ACL / PATH / Machine changes** | User-approved, backup-first scripts (`apply.ps1 -Approve`) with explicit UAC | Never run unsupervised auto-apply in `danger-full-access` |
| **ZCode workflows** | User interactive GUI only | Keep labeled `未验证` in automated compatibility claims until live-tested |

---

## 4. Non-Secret Audit Check

Run `scripts/audit.ps1` inside each Harness to capture boolean boundary telemetry without leaking values:

```powershell
powershell.exe -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "<skill-dir>/scripts/audit.ps1"
```

Key boundary fields emitted: `language_mode`, `proc_env_has_token_vars`, `proc_env_token_var_count`, `proc_path_has_harness_shim`, `proc_env_has_vfs_flag`, `harness_dsh_env_permission_mode`, `harness_workbuddy_skill_overrides_count`, `harness_zcode_runtime_status`.
