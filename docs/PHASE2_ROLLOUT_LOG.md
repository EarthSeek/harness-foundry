# Phase 1.5 补充核查与 Phase 2 L1 落地及回退记录

- **执行日期**：2026-12-07
- **执行边界声明**：
  - 全程**未启动 Claude Code**（未执行 `claude` 进程，P2-10/P2-11 仅为纯静态前置并由纯 Git Bash 与 JSON 校验确认）；
  - 全程**未执行 Windows 系统更新**（OS Build 保持 `26100.4652`，Codex 保持 `windows.sandbox = "elevated"`，未强切 MXC）；
  - P2-12（安装 `PowerShell 7.6.10 LTS MSI` 并清理旧版 `7.7.0.0` MSIX）系经用户于 2026-12-07 明确批准后按零停机顺序执行；未创建或推送任何 GitHub 远程仓库；
  - 全部被修改的既有配置文件均已在改动前逐字节备份至 `.gitignore` 忽略的 `local-snapshots/phase2-backups/2026-12-07/`（含 SHA-256 与 `pre-change-state.json`）。

---

## 一、Phase 1.5 补充核查结果（仅 DSH CLI）

| 核查项 | 方式与范围 | 实测结果 | 影响与提醒 |
|---|---|---|---|
| **DSH CLI 运行时版本** | 隔离临时目录运行 `dsh --version`（未启动 `dsh web`） | **`0.2.2-rc.1`**（纠正了 Phase 1 仅读外层 npm wrapper `@deepseek-ai/dsh` `0.1.1-rc.2` 的表象，实际指向 `D:\dsh\DSH Desktop` `0.14.0` 内置 `@deepseek-ai/dsh-*` `0.2.2-rc.1`） | `0.2.2-rc.1` 正是 `#12845` 对应版本，长会话应避免混用 Auto 审核 + PTC |
| **DSH Web Profile 配置树** | 隔离临时目录运行 `dsh --profile web --dump-config`（输出源头脱敏） | `Standard`/`PTC`/`Creator` 预设内均已启用 `compaction-basic`、`command-compact`、`tool-result-pruner`（`8192/4096/1024`）及一次性 `tool-pwsh`（**未命中 `#2367` 禁用缺陷**） | 捕获两项风险：① 顶层 `sandbox-policy` 默认表达式在未设 `DSH_PERMISSION_MODE` 时回落 `danger-full-access`，启动时须显式指定 `workspace-write`；② `workspace-changes` 默认启用，大仓需 `.gitignore` 排大目录 |
| **Claude Code `#81519` 症状核查** | 按用户禁令**未执行** | **`not_tested`** | 待用户未来亲自运行 Claude Code 观测是否卡顿后再决定是否应用 `.bashrc` 守卫或关闭 PS 工具 |

---

## 二、Phase 2 L1 必做项落地明细与验证结果

> **生效提示**：环境变量与新增 `winget` PATH 条目在**重开对应终端或重启各桌面 Agent 客户端**后对所有新进程全面生效。

| 编号 | 落地项目 | 修改前原值与作用域 | 修改后状态与实测验证 | 精确回退方式 |
|---|---|---|---|---|
| **P2-01** | 安装 **`ripgrep (rg)`**（`BurntSushi.ripgrep.MSVC`） | `not_installed` | **已安装并通过验证**：`ripgrep 16.0.0 (rev 669cb4c755)`，已入 User PATH | `winget uninstall --id BurntSushi.ripgrep.MSVC` |
| **P2-02** | 安装 **`fd`**（`sharkdp.fd`） | `not_installed` | **已安装并通过验证**：`fd 10.5.2`，已入 User PATH | `winget uninstall --id sharkdp.fd` |
| **P2-03** | 配置 `%USERPROFILE%\.ripgreprc` + `RIPGREP_CONFIG_PATH` | 文件不存在；User 变量 `unset` | **已生效并通过功能验证**：写入 `--max-columns=150` / `--max-columns-preview` / `--smart-case`；实测 413 字符超长行返回截断预览（`truncated: True`，`output_len=181`） | 删除 `%USERPROFILE%\.ripgreprc`，并将 User 级 `RIPGREP_CONFIG_PATH` 置空（因原值为 `unset`） |
| **P2-04** | 持久化 User 级 **`PYTHONUTF8=1`** 与 **`PYTHONIOENCODING=utf-8`** | User/Machine 均 `unset`（仅原 Process 有 `PYTHONUTF8=1`） | **已生效并通过验证**：新载入 User 变量后 `python -c "import sys; print(sys.flags.utf8_mode, sys.stdout.encoding)"` 输出 `1 utf-8` | 将 User 级 `PYTHONUTF8` 与 `PYTHONIOENCODING` 置空并重启终端 |
| **P2-05** | 开启 Git **`core.fsmonitor=true`** 与 **`core.untrackedCache=true`** | 两键均 `unset`（`core.fscache=true` 已在 `D:/Git/etc/gitconfig` 保持不动） | **已生效并通过验证**：`git config --show-origin --get-all` 确认两键位于 `%USERPROFILE%\.gitconfig` 且值为 `true` | `git config --global --unset core.fsmonitor` 与 `git config --global --unset core.untrackedCache` |
| **P2-06** | 关闭 CC Switch **`sessionAutoSyncEnabled`** | `true`（命中 `#9719` 高 CPU 风险） | **已生效并通过验证**：仅定向修改该字段为 `false`，JSON 解析通过，其余配置原样保留（`claudeConfigDir_is_wsl = false`） | 用 `local-snapshots/phase2-backups/2026-12-07/cc-switch-settings.json.bak` 覆盖恢复 `%USERPROFILE%\.cc-switch\settings.json` |
| **P2-07** | Codex `config.toml` 追加子代理并发上限 | 无 `[agents]` 段；`windows.sandbox = "elevated"` | **已生效并通过验证**：末尾追加 `[agents] enabled = true` 与 `max_concurrent_threads_per_session = 2`；核验 `windows.sandbox = "elevated"` 保持完好（未动 MXC） | 用 `local-snapshots/phase2-backups/2026-12-07/codex-config.toml.bak` 覆盖恢复 `%USERPROFILE%\.codex\config.toml` |
| **P2-08** | 落盘 5 端用户级极简《Windows 高效执行守则》 | 5 处文件均不存在（`false`） | **已落盘并通过验证**（每份 7 行、UTF-8 无 BOM，严守不降模型/思考强度红线）：`%USERPROFILE%\.codex\AGENTS.md`、`%USERPROFILE%\.gemini\AGENTS.md`（核验 `GEMINI.md` 不存在）、`%USERPROFILE%\.claude\CLAUDE.md`（纯文件写入，未启动 Claude）、`%USERPROFILE%\.zcode\AGENTS.md`、`%USERPROFILE%\.codebuddy\CODEBUDDY.md` | 直接删除上述 5 份新建文件即可完全还原 |
| **P2-09** | 核验用户自行安装的 **`uv`**（`astral-sh.uv`） | `not_installed` | **已安装并通过验证**：`uv 0.13.13 (2026-12-04 x86_64-pc-windows-msvc)`（WinGet 路径就绪） | `winget uninstall --id astral-sh.uv` |
| **P2-10** | Claude Code 纯静态 Git Bash 补丁（`%USERPROFILE%\.bashrc` + `CLAUDE_CODE_GIT_BASH_PATH` + `CLAUDE_CODE_USE_POWERSHELL_TOOL=0`） | `.bashrc` 不存在；两 User 变量均 `unset`（实测 `D:\Git\bin\bash.exe -lc` 加载 83 个 `__git*` 函数） | **已落盘并由纯 Git Bash 验证（未启动 `claude`）**：非交互登录态 `__git*` 由 **83 → 0**（总函数 145→2），交互态保留全部 83 个；User 级持久化 `CLAUDE_CODE_GIT_BASH_PATH=D:\Git\bin\bash.exe` 与 `CLAUDE_CODE_USE_POWERSHELL_TOOL=0` | 删除 `%USERPROFILE%\.bashrc`，清空上述两个 User 级环境变量 |
| **P2-11** | Claude Code `%USERPROFILE%\.claude\settings.json` 补 `idleCompaction: false` | `idleCompaction = unset`（已逐字节备份 `claude-settings.json.bak`） | **已落盘并通过 JSON 校验（未启动 `claude`）**：其余配置与 `env` 块原样保留 | 用 `local-snapshots/phase2-backups/2026-12-07/claude-settings.json.bak` 覆盖恢复 `%USERPROFILE%\.claude\settings.json` |
| **P2-12** | 安装官方 **`PowerShell 7.6.10 LTS (MSI)`** 并清理旧版 `7.7.0.0` MSIX | 仅存在 `Microsoft.PowerShell 7.7.0.0` MSIX（`WindowsApps\pwsh.exe` 别名）；`C:\Program Files\PowerShell\7\` 不存在 | **已按零停机顺序切换并通过全套复测**：① 官方 MSI（112.07 MB，SHA-256 `7D8DAEA48B450D4D62FCD1AC4D6FAA7AC2DB5E11ABA5061EE81B7496ADCA8C07` 精确匹配微软 `winget` 清单）以 `msiexec /passive /norestart ADD_PATH=1 REGISTER_MANIFEST=1 USE_MU=0 ENABLE_MU=0`（不触碰 Windows Update）安装至 `C:\Program Files\PowerShell\7\pwsh.exe`（ExitCode `0`）；② 验证 `7.6.10` 后卸载 `Microsoft.PowerShell_7.7.0.0` MSIX；③ `Get-Command pwsh -All` 唯一指向 `C:\Program Files\PowerShell\7\pwsh.exe`，ACL 含 `BUILTIN\Users` & `ALL APPLICATION PACKAGES: ReadAndExecute`；④ **Codex `elevated` 沙箱五组复测 5/5 ExitCode `0`**（详见 [`PHASE3A_EMPIRICAL_REPORT.md`](./PHASE3A_EMPIRICAL_REPORT.md) §四） | 在“设置 → 应用”或 `msiexec /x` 卸载 PowerShell `7.6.10`，再通过 `winget install --id Microsoft.PowerShell --source winget` 装回 `7.7.0` MSIX；原 MSI 安装包暂留于 `.gitignore` 忽略的 `local-snapshots/installers/` 供离线复用或手动清理 |
| **P2-13** | 开启 Git 全局 **`core.longpaths=true`** 与 **`core.quotepath=false`**，并增补仓库 `.gitattributes` | 两键均 `unset`（中文文件名在 `git status` 中被转义为 `"\344\270\255..."`） | **已生效并通过实测验证**：`git status --porcelain` 直接清晰输出 `?? 中文测试.txt`（零八进制转义）；`.gitattributes` 锁定 `research/raw/** -text` 与 `*.sh text eol=lf` 防止 Windows CRLF 污染原档 SHA-256 与 WSL2 脚本 | `git config --global --unset core.longpaths` 与 `--unset core.quotepath` |
| **P2-14** | 设置 User 级同卷 **`UV_CACHE_DIR=D:\.uv-cache`**（多盘 Windows NTFS 硬链接修复） | `UV_CACHE_DIR = unset`（默认 `C:\...\uv\cache`，跨卷至 `D:` 工作区触发 `Failed to hardlink` 退化拷贝） | **已实证并生效**：50 文件本地 wheel 对照实测，跨卷 `C:→D:` 耗时 `1,732.6 ms`（`hardlink_warn=True`），同卷 `D:→D:` 降至 **`1,136.7 ms`（快 1.52×，`hardlink_warn=False`）**；`uv cache dir` 验证返回 `D:\.uv-cache` | 清空 User 级 `UV_CACHE_DIR` 环境变量并按需删除 `D:\.uv-cache` |
| **P2-15** | 设置 User 级 **`DSH_PERMISSION_MODE=workspace-write`**（关闭 DSH `danger-full-access` 缺省回落风险） | `DSH_PERMISSION_MODE = <unset>`（`dsh --dump-config` 证实未设时默认 `danger-full-access` 且审批策略退化为 `'never'`） | **已生效并验证**：User 变量持久化为 `workspace-write`，同步调用本地 `dsh-pwsh-local` `resolvePwshPath()` 实证返回 `C:\Program Files\PowerShell\7\pwsh.exe` | 清空 User 级 `DSH_PERMISSION_MODE` 环境变量 |
| **P2-16** | 跨 6 端免管理员 **NTFS Junction** 零复制挂载 2 项实证 Skill（`windows-agent-preflight`、`wsl2-agent-preflight`） | 5 处用户全局 `skills/` 目录均无对应联接 | **全部 10 条联接创建并验通**：覆盖 `%USERPROFILE%\.agents\skills`（Codex+DSH）、`.gemini\config\skills`（Antigravity）、`.workbuddy\skills`（WorkBuddy 5.12.3）、`.zcode\skills`（ZCode 4.1.2）、`.claude\skills`（Claude 静态，未启进程），并实测 DSH Node `fs` 穿透联接解析 `SKILL.md` 无误 | 对各联接路径执行 `[System.IO.Directory]::Delete($dst)`（仅删联接本身，不触碰仓库源目录） |
| **P2-17** | **方案 A2 Windows OpenSSH 回环隧道入口**：生成专用无口令回环密钥 `%USERPROFILE%\.ssh\id_ed25519_wsl_ubuntu26`（NTFS ACL 锁定），写入 UTF-8 无 BOM LF `%USERPROFILE%\.ssh\config`（`Host wsl-ubuntu26` + `ProxyCommand wsl.exe -d Ubuntu -u dev -- /usr/local/bin/wsl-ssh-proxy`） | `.ssh\config` 不存在；既有 `id_ed25519` 保持不动 | **端到端验通**：从 `Ubuntu Stopped` 冷启 SSH（带 `ANTIGRAVITY_RESOLVING_ENVIRONMENT=1`）**`4,977.2 ms`**（ExitCode `0`），热连 **`462.6 ms`**；`ssh -L` 与 `ssh -T -D` SOCKS5 均通过（`SOCKS5_OK`） | 删除 `%USERPROFILE%\.ssh\config` 中 `Host wsl-ubuntu26` 块及 `id_ed25519_wsl_ubuntu26*` 密钥对 |
| **P2-18** | **CC Switch `4.0.48` Antigravity 双轨统计兼容**：以真实目录创建 `%USERPROFILE%\.gemini\antigravity-acp\{brain,conversations}`（另建反向 Junction `%USERPROFILE%\AI-Usage\Agy-WSL` → `.gemini\antigravity-acp`），并扩展 `%USERPROFILE%\AI-Usage\sync_usage.py`（已备份原稿 `sync_usage.py.bak`）新增 WSL 内 `sqlite3.backup()` + `PRAGMA journal_mode=DELETE` WAL 快照与停机零唤醒同步 | `.gemini\antigravity-acp` 与 `AI-Usage\Agy-WSL` 不存在；`sync_usage.py` 仅覆盖 Claude & ZCode | **隔离 WAL 自测 + 真实任务端到端入库全闭环（2026-12-08）**：① 停机期零唤醒（`Ubuntu stopped; skipped`）；② 真实 `pallets/flask` 验收后自动同步 `transcripts=1 dbs=1`（`QUICK_CHECK=ok`, `JOURNAL_MODE=delete`）；③ 排除 `.gemini\antigravity-acp` 设为 Junction 被 CC Switch 静默跳过的坑，改为真实目录后 CC Switch 立即自动入账 **`14/14` 步**（`session_log_sync` `37→38`、`v5:...:1212416:0:0`、`gemini-4-neon-high` `62,304 in / 19,050 out / 470,008 cache_read`），本机 `.gemini\antigravity` 零触碰 | `[System.IO.Directory]::Delete("$env:USERPROFILE\AI-Usage\Agy-WSL")`、删除 `%USERPROFILE%\.gemini\antigravity-acp` 并用 `local-snapshots/phase2-backups/2026-12-07/sync_usage.py.bak` 还原 `sync_usage.py` |
| **P2-19** | 跨 6 端 + `Ubuntu` 26.04 零复制挂载第 3 项实证 Skill（`windows-wsl-dual-track-routing`） | 各用户全局 `skills/` 目录均无该 Skill | 5 处 Windows 用户全局 `skills/` 目录全部建立免管理员 NTFS Junction 并验通；同步落盘 `Ubuntu` 26.04 `/home/dev/.agents/skills/` 并软链至 `~/.gemini/config/skills/` | Windows 侧用 `[System.IO.Directory]::Delete($dst)` 移除联接；`Ubuntu` 侧删除对应文件与软链 |
| **P2-20** | `%USERPROFILE%\.wslconfig` `[wsl2]` 永久配置 **`localhostForwarding=false`**（根治 `wslrelay.exe` 抢占 Antigravity SSH OAuth 回环端口 `EADDRINUSE`）+ 预热 `2.38.0` 远端服务端与 `gdrive`/`gdocs` 官方 SHA-256 二进制 | `.wslconfig` 仅含 `memory=8GB` / `swap=32GB`（默认 `localhostForwarding=true`）；`wslrelay.exe` 抢占 `127.0.0.1:42719` 致 Google 插件登录失败 | 已备份原档至 `%USERPROFILE%\.wslconfig.pre-oauth-relay.bak` 并重启 WSL2：`ssh wsl-ubuntu26` 经 `ProxyCommand` 冷启 **`7,322 ms`**、`WIN_PORT_2224_HIJACKED=NO`；远端 `(SSH: wsl-ubuntu26)` 顺利完成官方 Notion MCP（`~18 s` 实通）、Google Drive/Docs SSH OAuth 授权与沙箱代理链路实测、原生 `search_web`（`~6 s` 实通） | 用 `%USERPROFILE%\.wslconfig.pre-oauth-relay.bak` 覆盖还原 `%USERPROFILE%\.wslconfig` 并执行 `wsl --shutdown` |

---

## 三、刻意暂缓项（如实记录）

1. **Claude Code 进程运行态核验 —— `严格禁启（not_tested）`**：
   - 遵照用户明确禁令（含启动密码保护），全过程未启动 `claude` 进程；上述 P2-10/P2-11 均为纯静态文件/环境变量前置准备，已通过纯 `D:\Git\bin\bash.exe` 与 JSON 校验确认无语法错误。
2. **Codex MXC 与 Antigravity AppContainer 沙箱升级 —— `刻意暂缓`**：
   - 遵照“暂不考虑系统更新”，当前 OS Build `26100.4652` 不满足两项原生沙箱最低补丁门槛，待未来升级 OS 后再评估。
3. **PowerShell `7.6.10` vs `7.7.0` 双 ZIP 纯运行时隔离对照 —— `按需待定`**：
   - 本机已通过 P2-12 切至团队兼容性基线 `7.6.10 LTS (MSI)` 并实证修复 Codex `elevated` 沙箱 Error 5；纯运行时性能差异按 `ADR-003` 保持开放状态，未来如需对比再以双 self-contained ZIP 隔离实测。
