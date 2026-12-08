# 一键发给本机 Agent 自查并按优先级优化提示词 / Copy-Paste Self-Audit Prompt

> **用法**：直接复制下方对应语言的完整提示词，粘贴发给你本机正在使用的任意 AI Coding Agent（**OpenAI Codex / DeepSeek Harness (DSH) / 腾讯 WorkBuddy / Google Antigravity / 智谱 ZCode / Anthropic Claude Code**）。Agent 会先执行**严格零写入、零凭据泄露的只读体检**，再按 **`P0 安全止血 → L1 必做高收益 → L2 按需进阶 → L3 WSL2 双轨 → P3 反模式排雷`** 给出清晰结论与逐项回退方案，待你逐项确认后再改动。
>
> 如需按自己实际安装的 Harness 动态裁剪提示词，也可以直接打开交互式可视化看板 [`site/index.html`](../site/index.html) → **「优先级清单与一键自查提示词」** 模块勾选生成。

---

## 简体中文版（直接复制发给本机 Agent）

```text
请参照本仓库的实证规范（`data/playbooks/optimization-playbooks.json`、`docs/TEAM_UPGRADE_GUIDE.md`、`docs/WINDOWS_GUI_WSL2_BACKEND_STUDY.md` 及 `.agents/skills/`），对我这台 Windows（及 WSL2，如已安装）机器上的 AI Agent 执行环境做一次【严格只读、零写入、零凭据泄露】的自查诊断，并按优先级输出清晰可执行报告。

【硬性安全红线】
1. 本轮严禁修改任何宿主机持久配置（环境变量、注册表、PATH、Git 全局配置、.wslconfig、各 Agent 配置文件）、严禁安装/卸载软件、严禁启动未运行的 Agent 进程或代理服务（尤其不要启动我未授权启动的 CLI）。
2. 严禁输出任何敏感凭据、API Key、OAuth Token、真实用户名、主机名或 `git config --global --list` 全量配置；路径一律脱敏为 `%USERPROFILE%` / `<user>`。
3. 严禁以“降低模型等级、降低思考强度、关闭 OS 沙箱、关闭防病毒”或安装 RTK/Headroom 等有损压缩代理作为优化建议。

【请按顺序只读检查】
1. Windows 公共底座：OS Build（核对 Codex MXC `26100.9278+` 与 Antigravity AppContainer 门槛）、`Get-Command pwsh -All`（核查是否为每用户 MSIX `WindowsApps` 导致跨沙箱 Error 5，基准推荐系统级 `PowerShell 7.6.10 LTS MSI`）、`rg`/`fd`/`uv`/`git`、User 级 `PYTHONUTF8`/`RIPGREP_CONFIG_PATH`/`UV_CACHE_DIR`（是否与活跃工作区同盘防硬链接退化）、Git `core.fsmonitor`/`core.untrackedCache`/`core.longpaths`/`core.quotepath`、`Get-ExecutionPolicy -List`、`where.exe bash` 顺序、以及 CC Switch `sessionAutoSyncEnabled`（防 `#9719` 高 CPU）。
2. 按本机实际已安装的 Harness 做白名单只读专项核查：
   - **DeepSeek Harness (DSH)**：检查 User 级 `DSH_PERMISSION_MODE` 是否显式设为 `workspace-write`（防默认回落 `danger-full-access`）、运行时版本、`Standard` vs `minimal`（禁持久化 pwsh）、剪枝/压缩配置及大仓 `.gitignore`。
   - **腾讯 WorkBuddy**：检查实际运行目录 `%USERPROFILE%\.workbuddy\settings.json`（非 `.codebuddy`）中的文件沙箱规则是否启用、`enableModelOptimization.enabled` 是否为 `false`、`mcp.json` 是否精简；若安装了 Code CLI，核查 `CODEBUDDY_CONFIG_DIR` 隔离与 Git Bash 存在性。
   - **OpenAI Codex**：检查 `%USERPROFILE%\.codex\config.toml` 白名单键（`windows.sandbox` 是否与当前 OS Build 匹配、是否误混新旧沙箱字段、`max_concurrent_threads_per_session`、是否误挂 `\\wsl.localhost` 红线、是否存在 `AGENTS.override.md` 遮蔽）。
   - **Google Antigravity**：检查 `~/.gemini/AGENTS.md` 是否存在且无重复 `GEMINI.md`、MCP 懒加载与闲置插件、是否需要配置 WSL2 回环 SSH（含 `ssh.socket` 屏蔽、`ProxyCommand`、沙箱 `/etc/ripgreprc` 与真实目录 `~/.gemini/antigravity-acp`）。
   - **智谱 ZCode**：检查 `%USERPROFILE%\.zcode\v2\setting.json` 中 `nativeSearchEnhancementsEnabled`、托管 WSL 盘 CLI 底座与空闲回收命令 `zcode stop --json`。
   - **Anthropic Claude Code**（仅静态只读检查，绝不代启进程）：检查 `~/.bashrc` 非交互 `__git*` 守卫、`CLAUDE_CODE_GIT_BASH_PATH`、`CLAUDE_CODE_USE_POWERSHELL_TOOL=0` 与 `idleCompaction`。
3. 若本机装有 WSL2（仅在已有运行盘或经我确认后读取）：检查 `/etc/wsl.conf`（`appendWindowsPath` / `/mnt/` PATH 污染）、活跃代码是否误放 `/mnt/` 9P 慢区、`rg`/`fd`/`jq`/`sqlite3`/`uv`/`bwrap`/`socat` 与 `inotify` 限额。

【输出格式要求】
请用简洁清晰的中文表格输出 5 个区块，最后等我批准再执行任何修改：
1. **已健康项（无需改动）**
2. **P0 安全止血 / 报错修复（最高优先级）**
3. **L1 必做高确定性优化（附改动前原值与精确回退命令）**
4. **L2 / L3 按需进阶建议（如 WSL2 双轨路由、PTC/Code Mode）**
5. **P3 风险提醒（是否误踩反模式）**
```

---

## English Version (Copy & Paste Directly to Your Local Agent)

```text
Using this repository's empirical playbooks (`data/playbooks/optimization-playbooks.json`, `docs/TEAM_UPGRADE_GUIDE.md`, `docs/WINDOWS_GUI_WSL2_BACKEND_STUDY.md`, and `.agents/skills/`), run a STRICTLY READ-ONLY, ZERO-WRITE, ZERO-CREDENTIAL-LEAK audit of my Windows (and WSL2, if installed) AI coding agent environment and output a prioritized optimization plan.

[Hard Safety Redlines]
1. Do NOT modify any persistent host settings (env vars, registry, PATH, git global config, .wslconfig, or harness configs), do NOT install/uninstall software, and do NOT launch idle or restricted agent CLIs.
2. Never print API keys, OAuth tokens, real usernames, hostnames, or `git config --global --list`. Redact paths as `%USERPROFILE%` / `<user>`.
3. Never recommend downgrading model tier, lowering reasoning effort, disabling OS sandboxes/antivirus, or installing lossy output-rewriting proxies (RTK/Headroom).

[Read-Only Checks to Perform]
1. Windows Foundation: OS Build (check Codex MXC `26100.9278+` and Antigravity AppContainer gates), `Get-Command pwsh -All` (flag per-user MSIX `WindowsApps` Error 5 risk vs system-wide `PowerShell 7.6.10 LTS MSI`), `rg`/`fd`/`uv`/`git`, User `PYTHONUTF8`/`RIPGREP_CONFIG_PATH`/`UV_CACHE_DIR` (same volume as active repos), Git `fsmonitor`/`untrackedCache`/`longpaths`/`quotepath`, `ExecutionPolicy`, `where.exe bash`, and CC Switch `sessionAutoSyncEnabled` (`#9719`).
2. Installed Harness Audits (whitelist read-only keys only):
   - **DeepSeek Harness (DSH)**: Verify User `DSH_PERMISSION_MODE=workspace-write` (prevents default fail-open `danger-full-access`), avoid `minimal` persistent pwsh, verify pruning/compaction & `.gitignore` for `dsh-workspace-changes`.
   - **Tencent WorkBuddy**: Audit real Desktop 5.12+ root `%USERPROFILE%\.workbuddy\settings.json` (not `.codebuddy`) for active file sandbox rules, `enableModelOptimization.enabled == false`, lean `mcp.json`; if Code CLI is installed, verify `CODEBUDDY_CONFIG_DIR` isolation and Git Bash presence.
   - **OpenAI Codex**: Audit `%USERPROFILE%\.codex\config.toml` (`windows.sandbox` vs OS Build, no mixed legacy/new sandbox keys, `max_concurrent_threads_per_session`, zero `\\wsl.localhost` mounts, no shadowing `AGENTS.override.md`).
   - **Google Antigravity**: Verify `~/.gemini/AGENTS.md` without duplicate `GEMINI.md`, lean lazy MCPs, and (if using WSL2 SSH) `ssh.socket` masking, `ProxyCommand`, sandbox `/etc/ripgreprc`, and real-dir `~/.gemini/antigravity-acp`.
   - **Zhipu ZCode**: Verify `nativeSearchEnhancementsEnabled` in `%USERPROFILE%\.zcode\v2\setting.json`, WSL distro CLI tools, and `zcode stop --json` idle RAM recovery.
   - **Anthropic Claude Code** (static read-only only; do not launch): Verify `~/.bashrc` non-interactive `__git*` guard, `CLAUDE_CODE_GIT_BASH_PATH`, `CLAUDE_CODE_USE_POWERSHELL_TOOL=0`, and `idleCompaction`.
3. WSL2 Foundation (only if present): Check `/etc/wsl.conf` (`appendWindowsPath`, `/mnt/` PATH pollution), active repos on `ext4` vs `/mnt/` 9P, `rg`/`fd`/`jq`/`sqlite3`/`uv`/`bwrap`/`socat`, and `inotify` limits.

[Required Output Format]
Output 5 crisp sections and wait for my explicit approval before changing anything:
1. Already Healthy (Skip)
2. P0 Security & Failure Fixes (Highest Priority)
3. L1 High-Confidence Must-Dos (with current values & exact rollback commands)
4. L2 / L3 Optional & Dual-Track Upgrades
5. P3 Anti-Pattern Warnings
```
