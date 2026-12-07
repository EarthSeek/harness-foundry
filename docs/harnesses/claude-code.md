# Anthropic Claude Code 专项优化方案（Windows CLI / Desktop / WSL2）

- **文档状态**：`Stage C 纯静态配置与 Skills 联接已就绪（2026-12-07）；严禁代启 claude 进程（运行态 not_tested）`
- **研究版本基准**：CLI `v2.1.337` / Desktop `v7.37095+`；**本机实测版本**：CLI **`2.1.327`**（`%APPDATA%\npm\claude.cmd`；Desktop：`not_installed`）
- **关联证据**：`EV-H01`、`EV-H02`、`EV-H03`、`EV-T01`、`EV-T03`、`EV-T06`

---

## 1. 架构与执行器摘要

- **默认执行模型**：单次非交互 Shell（Bash 或 PowerShell），每次回放会话初始 Shell 快照；仅在命令退出码为 0 且位于工作目录内时延续 `cwd`，环境变量默认不跨调用持久化。
- **Windows 默认 Shell**：装有 Git Bash 时同时暴露 Bash 与 PowerShell 双工具（无 Git Bash 时回退 PowerShell）；官方提供 `CLAUDE_CODE_USE_POWERSHELL_TOOL=0` 关闭 PowerShell 工具。
- **原生 OS 沙箱（官方文档核实）**：**原生 Windows 不支持内置 Bash OS 沙箱**；仅在 WSL2 / Linux 下支持 `bubblewrap + socat`，且沙箱仅包裹 Shell 命令，内置读写/WebFetch/本地 MCP 运行在沙箱之外。

---

## 2. L1 条件化止血方案（先确认版本、依赖与症状再实施）

1. **按工具链依赖与实测表现评估关闭 Windows PowerShell 工具（`EV-H01`）** `[先 Phase 1 确认 Git Bash 可用与工作流依赖]`
   - 背景：`#101009` 报告 Windows PowerShell 工具每次调用启动两次进程（AST 解析 + 执行），单机实测会话中位 1,345 ms（Bash 137 ms、内置 Read 86 ms），且易撞上 PS 5.1 乱码（`#83928`）。
   - 条件实施：确认本机 Git Bash 可用且日常工作流不强依赖内置 PowerShell 工具后，记录原值并设用户级环境变量 `CLAUDE_CODE_USE_POWERSHELL_TOOL=0`（偶发需要 PowerShell 时可在 Bash 内单次调用 `pwsh -NoProfile -Command ...`）。
2. **仅在复现相同快照症状时应用 `~/.bashrc` 4 行守卫（`EV-H02`）** `[先核实症状，不盲改]`
   - 版本与证据边界：`#81519`（2,343 ms → 175 ms）实测来自 **CLI `2.1.220` 的特定 Git Bash 快照**（虽已 Closed not planned，但在文档基准 `2.1.337` 上是否仍命中属待核查）。
   - 条件实施：仅在确认本机存在相同 Git Bash 快照慢回放症状后，备份 `%USERPROFILE%\.bashrc`（记录原文件）并在末尾追加 4 行非交互守卫（保留交互式终端补全）：
     ```bash
     case $- in
         *i*) ;;
         *) unset -f $(declare -F | awk '{print $3}' | grep '^_\+git') 2>/dev/null || true ;;
     esac
     ```
3. **独立评估 `idleCompaction` 并严守 Prompt Cache 纪律（`EV-H03`、`EV-T01`、`EV-T03`）**
   - `idleCompaction: false`（`v2.1.290+`，写入 `~/.claude/settings.json`）按个人长会话静置习惯独立评估（记录原配置）；
   - 保持 `disableWindowsBashCommandSplit` 默认 `false`（防超 ~7,000 字符命令截断）与 `ENABLE_TOOL_SEARCH` 默认开启；
   - **严禁压低自动压缩阈值**（64.8K 致成功率跌 24.4 pp）、**严禁任务中途切模型/降思考强度/开关 `/fast`/热插拔 MCP**、回溯用 `/rewind` 替代 `/compact`；
   - 全局守则放 `%USERPROFILE%\.claude\CLAUDE.md`，项目仓同时有 `CLAUDE.md` 与 `AGENTS.md` 时须用 `@AGENTS.md` 导入（`EV-T06`）。
4. **缓解 MSYS2 长开机退化（`EV-H03`）**：精简 `~/.claude/statusline-command.sh` 避免高频派生子进程；若连续开机多日后 Git Bash 明显劣化（`#80670`），重启电脑或将长任务迁入 WSL2。
5. **回退**：按修改前备份恢复原环境变量值（原未设则清空）、还原原 `.bashrc` 与 `settings.json`。

---

## 3. L2 可选方案

1. **按量 API Key 用户评估 `"promptCacheTtl": "1h"`（`EV-T01`）**：仅限按量 API 计费且常在审阅 Diff 时停顿 5–10 分钟的用户（订阅用户主会话官方已默认 1 小时，无需额外配置）。
2. **启用官方原生低 Schema LSP 插件（`EV-T08`）** `[EXP-05 LSP 子项]`：如 `/plugin install pyright-lsp@claude-plugins-official` 或 `clangd-lsp`，替代常驻 11.4K 前缀的重型 Serena MCP。
3. **`bashOutputMaxChars` 输出截断标定（`EV-T09`）**：替代已废弃的 `BASH_MAX_OUTPUT_LENGTH`（`v2.1.261+`，上限 128K），可在长报错日志场景小规模对照测试。
4. **实验性 JS Code Mode（`CLAUDE_CODE_EXPERIMENTAL_CODE_MODE=1`）（`EV-T07`）** `[EXP-04]`：仅交互终端 CLI 生效（`v2.1.323+`，不支持 Desktop/VS Code/Remote Control；单脚本 10 分钟超时），默认不开，仅多文件/MCP 批处理时按需测试。
5. **精简冗余内置工具与云连接器**：不用云连接器可设 `"disableClaudeAiConnectors": true`；定期跑 `/skill-doctor`。

---

## 4. L3 进阶方案（WSL2 强沙箱主轨与 OTel）

1. **WSL2 原生 CLI + `bubblewrap` + `socat` + Auto Mode（`EV-H03`）**：安装 `bubblewrap` 与 `socat`（Ubuntu 24.04 配置 AppArmor 放行），在 WSL `~/.claude/settings.json` 启用 `sandbox.enabled: true`、`allowUnsandboxedCommands: false` 与敏感凭据路径 `deny`（`~/.ssh`、`~/.aws/credentials`）；Desktop WSL 会话适合 Diff 审阅但不支持 Plugins 与内置终端；遇 SIGKILL 残留 0 字节文件跑 `claude doctor`；严禁采用非官方 `subst W:` 劫持或 WSLg 硬跑 Linux Desktop。
2. **原生全信号 OTel 采集（`EV-G12`）**：在用户级 `~/.claude/settings.json` 的 `env` 块配置 OTLP gRPC 至 `http://127.0.0.1:4317`（项目级配置无法启用 OTel）。
3. **异步测试 Hooks 与多 Worktree**：耗时 `PostToolUse` 测试钩子配 `async`；并行任务用 `--worktree`（`/rewind` 不追踪 Bash 或子 Agent 修改，不可替代 Git 提交）。

---

## 5. 已知缺陷与版本状态台账

| Issue / 来源 | 现象与根因 | 观察版本与基准状态（2026-12） | 本机核查结论 |
|---|---|---|---|
| `anthropics/claude-code#101009` | Windows PowerShell 工具双进程启动（中位 1,345 ms） | Open（官方提供 `CLAUDE_CODE_USE_POWERSHELL_TOOL=0`） | `[待核查]` |
| `anthropics/claude-code#81519` | Windows Git Bash 快照回放 88 个 `__git_*` 函数固定耗 2,343 ms | **原测于 CLI `2.1.220`**；Closed not planned（`2.1.337` 待核查） | `[待验症状]` |
| `anthropics/claude-code#80670` | MSYS2 Desktop Heap 随开机时长退化 | Closed not planned | `[待核查]` |
| `anthropics/claude-code#83928` | 无 `pwsh` 时 PS 5.1 缺 `&&` 且 ANSI/BOM 乱码 | Open | `[待核查]` |

---

## 6. 分阶段核查与验证

- **Phase 1 被动清点结果（2026-12-07，[`BASELINE_SNAPSHOT.md`](../BASELINE_SNAPSHOT.md)）**：
  - 安装入口：npm CLI **`@anthropic-ai/claude-code` `2.1.327`**（`%APPDATA%\npm\claude.cmd`）；原生二进制 `.local\bin\claude.exe` 与 Claude Desktop 均为 `not_installed`。
  - 配置白名单：`CLAUDE_CODE_USE_POWERSHELL_TOOL` 在环境变量与 `settings.json` 均 `unset`；`%USERPROFILE%\.bashrc` 不存在（无 4 行补丁）；`%USERPROFILE%\.claude\CLAUDE.md` 与 `statusline-command.sh` 均不存在；`settings.json` 存在（`idleCompaction`、`sandbox.enabled`、`promptCacheTtl`、`bashOutputMaxChars` 均 `unset`，`has_env_block = true`）；Git Bash 二进制存在于 `D:\Git\bin\bash.exe`（未入系统 PATH）。
  - Phase 2 纯静态前置更新（2026-12-07，[`PHASE2_ROLLOUT_LOG.md`](../PHASE2_ROLLOUT_LOG.md)，全程未启动 `claude`）：经纯 `D:\Git\bin\bash.exe -lc` 实测确认默认加载 **83 个 `__git*` 函数**（总函数 145）；已创建 `%USERPROFILE%\.bashrc` 4 行守卫并实测非交互降至 **0 个 `__git*`**（交互态保留 83 个），已设 User 级 `CLAUDE_CODE_GIT_BASH_PATH=D:\Git\bin\bash.exe`、`CLAUDE_CODE_USE_POWERSHELL_TOOL=0`，已备份原 `settings.json` 并添加 `idleCompaction: false`，且已落盘 `%USERPROFILE%\.claude\CLAUDE.md`。
  - Stage C 纯静态补充（2026-12-07，严守零启动禁令）：已通过免管理员 NTFS Junction 将 2 项实证 Skill 挂载至 `%USERPROFILE%\.claude\skills\`；同时在 WSL2 `Ubuntu-24.04`（`earthseek`）补齐 `rg`/`fd`/`jq`/`sqlite3`/`uv 0.13.13`/`bwrap`/`socat`/`inotify=512` 与 `~/.agents/skills/wsl2-agent-preflight`，为未来 Linux 强沙箱轨备齐底座（全程未启动 Windows 或 Linux `claude` 进程）。
  - Claude Code 自身运行态与 `/usage` 遵令保持 `not_tested`，待用户本人输入启动密码后实测观察。
