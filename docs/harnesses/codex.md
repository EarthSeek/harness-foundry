# OpenAI Codex 专项优化方案（Windows Desktop / CLI / IDE Extension）

- **文档状态**：`Stage C 专项优化与 PowerShell 7.6.10 MSI 闭环验证已完成（2026-12-07）；MXC 暂不适用当前 OS（not_tested）`
- **研究版本基准**：CLI `rust-v0.174.0` / Desktop `26.1120`；**本机实测版本**：Desktop MSIX **`26.1201.5006.0`**（独立 PATH CLI：`not_installed`）
- **关联证据**：`EV-H04`、`EV-H05`、`EV-H06`、`EV-PS03`、`EV-T04`、`EV-T09`

---

## 1. 架构与执行器摘要（区分官方源码事实与渠道差异）

- **执行模型（`rust-v0.174.0` 核实）**：`unified_exec`（可恢复 PTY）与 `code_mode_host` 均默认启用，独立的 `code_mode` 标志默认关闭；`unified_exec.rs` 已显式处理 Windows 沙箱与 MXC 分支（**不能泛化为“Windows 沙箱下统统回落经典执行路径”**，具体行为因 CLI 版本标签、Desktop 渠道与托管策略而异）。另内置 `apply_patch` 与 `rg.exe`。
- **Windows 默认 Shell**：PowerShell（新版优先调用 `pwsh.exe`）；暂不支持原生切至 Git Bash（桌面端设置页“Integrated terminal shell”仅影响 UI 终端面板）；Windows PowerShell 暂不支持 `shell_snapshot`。
- **Windows 原生沙箱与策略边界**：
  - **MXC** 需 Win11 24H2 `26100.9278+` 或 25H2 `26200.9278+`；
  - `features.prefer_mxc` 在**独立 CLI 默认关闭**，消费版 Desktop 可自动偏好，实际选择仍受本机能力与企业托管策略限制；
  - 仅在自动选择模式下才可能使用既有后端；**显式指定 `windows.sandbox = "mxc"` 若不可用或被禁止会直接失败，且运行中命令失败不会触发回退**。
  - WSL2 侧使用 **bubblewrap**（`0.115+` 停支 WSL1）。

---

## 2. L1 必做与条件化配置（区分官方事实与团队取值选择）

1. **架构红线：绝不在 Windows 原生项目混挂 `\\wsl.localhost\...`（`EV-H04`）**
   - 混挂 UNC 目录会毒化该项目的 Windows 沙箱刷新状态（`#35380`）；Desktop WSL 模式跨 `/mnt/c` 扫 `.tmp/plugins` 亦存在长延迟报告（`#26149`/`#26766`）。
2. **核查并整理 `%USERPROFILE%\.codex\config.toml`（`EV-H05`、`EV-T04`）** `[先 Phase 1 白名单清点 → 备份原值后实施]`
   - **配置层与冲突检查**：新权限档案通过 `default_permissions` 选择，须检查所有已加载配置层与 CLI 覆盖，**严禁将旧沙箱配置（`sandbox_mode` / `sandbox_workspace_write`）与新权限档案叠加**；当前官方配置参考不支持用户直接设置 `approval_policy = "untrusted"`（项目级 `trust_level` 是另一字段，勿混淆）；不在全局硬编码 `model_context_window` 或压低 `model_auto_compact_token_limit`；`[profiles]` 在 `#14456` 中维护者仅说明**正在考虑弃用（尚未正式弃用）**，使用前应逐字段核对当前版本支持度。
   - **团队建议的精简参考项（区分事实与取值选择）**：
     ```toml
     # [条件启用] 关闭 login-shell 加载；注意会跳过依赖登录 Shell 加载的工具环境，须按本机工具链评估
     # allow_login_shell = false

     # [按需启用] 仅确认 Win11 Build 达标且需要 CLI 偏好 MXC 时启用（非硬强制显式 mxc）
     [features]
     prefer_mxc = true

     # [团队选择] agents.max_concurrent_threads_per_session 统计派生线程（不含主线程）；
     # 取值 2 属团队防成本放大初值选择，并非论文验证的普遍最优常数，可按任务调整
     [agents]
     enabled = true
     max_concurrent_threads_per_session = 2
     ```
   - **回退**：按修改前备份还原原 `config.toml`（保持原有键与作用域）。
3. **部署用户级极简守则并防覆盖（`EV-T06`）**
   - 放 `%USERPROFILE%\.codex\AGENTS.md`（合并读取上限 32,768 字节；同级若存在 `AGENTS.override.md` 会**完全覆盖**而非合并）。
4. **PowerShell `pwsh` 路径与安装封装兼容性（`EV-PS03`，团队基线已本机闭环验证）**
   - 在 Win11 `<26100.9278` 使用 `elevated` 沙箱时，本机已实测证实每用户 MSIX 版 `pwsh` 会报 `CreateProcessAsUserW failed: 5`，而切换至标准系统路径 **`PowerShell 7.6.10 LTS (MSI)`**（`C:\Program Files\PowerShell\7\pwsh.exe`）后 5/5 全部通过（且沙箱内 PowerShell 自动以 `ConstrainedLanguage` 模式运行并可无损读取 UTF-8）；偏好留用 `7.7.0` 则需升级至 MXC 或采用标准目录 self-contained ZIP（详见 [`powershell-7.6-vs-7.7.md`](../../research/topics/powershell-7.6-vs-7.7.md)）。

---

## 3. L2 可选方案

1. **`Git\bin` 入系统 PATH（排 `System32` 前）（`EV-H06`）**：仅在明确需要 Codex 调 Bash 且命中回落 `cmd.exe`（`#62995`/`#40328`/`#64717`）时评估。
2. **MCP 工具白名单与启动超时区分**：对各 MCP 使用 `enabled_tools = [...]` 收窄工具集合；注意官方配置参考中每服务 **`startup_timeout_sec` 默认为 10 秒**，勿与其他阶段超时混淆。
3. **`tool_output_token_limit` 拐点标定（`EV-T09` · [`ADR-010`](../decisions/ADR-010-exp02-codex-tool-output-token-limit.md)）**：控制单条工具输出存入历史的预算（`0.174.0` 模型目录可见 `10000` 条目，写入历史按 `×1.2` 约 `48,000` UTF-8 字节）；2026-12-22 本机实扫离线回放（`564` 文件 / `557` 独立会话含 `.jsonl.zst`、`12,076` 去重请求，`$729.26`）测得全部历史 `2000` 上限 **`14.66%`**（4 B/tok）/ **`19.55%`**（3 B/tok）达到 `10%` 门槛，但 `2026-12-07` 之后仅 **`3.97%`**（约 `$9/月`，同期主力模型换为 `gpt-6.3-astra` 占之后费用 `91%`，差距不可归因于 `.ripgreprc`/`rg`/`fd`），低于付费试验价值，故**本机不启动第二步并保持默认**（不推广为“2000 对所有人都不值得”）。主力模型更换或长日志任务明显增多时可重跑 `python -B -X utf8 bench/replay_codex_tool_limit.py`，近 30 天上限达 `10%` 再考虑付费对比。
4. **长编译防空轮询与旧 `elevated` 代理冲突**：静默构建频现 `functions.wait` 可评估 `features.code_mode.default_exec_yield_time_ms`；若用旧 `elevated` 沙箱遇 `apply_patch` 代理故障（`#29072`/`#30964`），核查 `.sandbox/setup_marker.json` 中的 `proxy_ports`。
5. **`C:\Tools\bin` 镜像与 `/inheritance:r` ACL 加固（按需可选，非默认步骤，`ADR-008` / `ADR-011`）**：仅当 Codex Windows 沙箱读不到 `%LOCALAPPDATA%` 下的 WinGet 工具（`rg`/`fd`/`uv`/`jq`）时按需启用 `apply.ps1 -Action MachineToolMirror` 与断继承只读 ACL；不需要在未命中此问题的机器上默认执行。

---

## 4. L3 进阶方案（WSL2 独立 CLI、Worktree 与 OTel）

1. **Linux/大仓库项目独立 WSL2 CLI 轨道（`EV-H04`）**：在 WSL2 ext4 原生运行 `codex` CLI 并设 `export CODEX_HOME="$HOME/.codex"`（Ubuntu 24.04 加载 `bwrap-userns-restrict`）；若临时留 Desktop WSL 遇卡顿可评估 `[features] plugins = false`。
2. **Worktree 并行与计划落盘**：并行任务用 `/worktree`，长任务落盘 `PLANS.md`；无人值守组合为 `:workspace` 权限档案 + 独立 Worktree + `approval_policy = "never"`（注意 MXC 前台命令退出会回收残留子进程，且 `deny-read` 为进程启动时快照）。
3. **原生 OTel 采集（`EV-G12`）**：在 `config.toml` 配置 `[otel]` 指向本地 `127.0.0.1:4317`（默认 `log_user_prompt = false`）。

---

## 5. 已知缺陷与版本状态台账

| Issue / 来源 | 现象与根因 | 报告基准状态（2026-12） | 本机核查结论 |
|---|---|---|---|
| `openai/codex#26149` / `#26766` | Desktop WSL 模式跨 `/mnt/c` 扫插件缓存耗 91–177s | Open（`#26985` 虽 Closed 未根治） | `[待核查]` |
| `openai/codex#35380` | Windows 项目混挂 `\\wsl.localhost` 毒化沙箱 | Open | `[架构红线规避]` |
| `openai/codex#32060` / `#26803` / `#18937` | `WindowsApps\pwsh.exe` alias / 沙箱跨用户 spawn 失败 | `#26803` 单机 `0.148.0` 对 MSIX/MSI 绝对路径均通过（限该窗口） | `[已本机闭环：7.7 MSIX elevated 复现 Error 5 → 切 7.6.10 MSI 5/5 通过]` |
| `openai/codex#62995` / `#40328` / `#64717` | 缺 `bash.exe` 静默回退 `cmd.exe`；Desktop 忽略 `PATH` 覆盖 | Open | `[待核查]` |
| `openai/codex#53943` | VS Code Codex 扩展常驻 `node_repl.exe` 锁句柄致 `os error 32` | Open | `[待核查]` |
| `EV-CX01`（2026-12-21 本机沙箱对照） | 桌面用户启 `git fsmonitor--daemon` 后，沙箱内 `git status`/`ls-files` 3/3 报 `fsmonitor_ipc__send_query: unspecified error`（退出码 `0`）；Antigravity 桌面态同仓 `0` 报错 | 跨身份 Named Pipe ACL 边界 | `[单次 -c core.fsmonitor=false，或 Codex 主力仓设 local core.fsmonitor=false 保留 untrackedCache]` |
| `EV-CX02`（2026-12-21 本机沙箱对照） | 沙箱内调用 `Git\bin\bash.exe` / `usr\bin\bash.exe` 3/3 报 `NtCreateDirectoryObject(\BaseNamedObjects\msys-...): 0xC0000022`（`-1073741502`）；桌面态 `0` 报错 | Windows AppContainer/受限令牌内核隔离设计 | `[预期边界，勿放松沙箱；Codex Windows 沙箱统一用系统级 pwsh MSI]` |

---

## 6. 分阶段核查与验证（严格区分被动清点与主动探测）

- **Phase 1 被动清点结果（2026-12-07，[`BASELINE_SNAPSHOT.md`](../BASELINE_SNAPSHOT.md)）**：
  - 安装入口：Desktop MSIX `OpenAI.Codex` `26.1201.5006.0`（内含 `codex.exe`、`codex-code-mode-host.exe`、`codex-windows-sandbox-service.exe`）；独立 PATH CLI `not_installed`。
  - **OS 门槛告警**：本机 Win11 24H2 Build 为 **`26100.4652`**（低于 MXC 要求 `26100.9278+`），`config.toml` 当前为 `windows.sandbox = "elevated"`，**在升级 OS 补丁前严禁强设 `windows.sandbox = "mxc"`**。
  - 配置白名单（Phase 2 后）：已于 2026-12-07 备份原配置并追加 `[agents] enabled = true`、`max_concurrent_threads_per_session = 2` 且落盘 `%USERPROFILE%\.codex\AGENTS.md`（详见 [`PHASE2_ROLLOUT_LOG.md`](../PHASE2_ROLLOUT_LOG.md)）；`windows.sandbox = "elevated"` 保持完好；`mcp_servers = 1`、`profiles = 0`、`allow_login_shell` 暂未改动；Git Bash 位于 `D:\Git\bin\bash.exe` 且未入 PATH。
- **Phase 3A / 3B `elevated` 沙箱闭环实测结果（2026-12-07，[`PHASE3A_EMPIRICAL_REPORT.md`](../PHASE3A_EMPIRICAL_REPORT.md) §三–§四）**：
  - **切换前（`7.7.0` MSIX）**：使用内置 `codex.exe`（`0.174.0-alpha.17`）在隔离目录运行 `codex sandbox --`：`cmd.exe`（`0`）与内置 PS 5.1（`0`）通过，而 **`%LOCALAPPDATA%\Microsoft\WindowsApps\pwsh.exe` 别名**与 **`C:\Program Files\WindowsApps\Microsoft.PowerShell_7.7.0.0_...\pwsh.exe` 包内路径**均报 **`CreateProcessAsUserW failed: 5 (拒绝访问。)`**。
  - **切换后（`7.6.10` LTS MSI，`C:\Program Files\PowerShell\7\pwsh.exe`）**：全路径调用、裸 `pwsh.exe`（经系统 PATH）、沙箱内默认 `Get-Content -Raw` 读取中文 UTF-8（`True / 17`）以及 PS 5.1 / `cmd.exe` 对照组 **5/5 全部返回 ExitCode `0`**；同时实测观察到 Codex `elevated` 沙箱内 PowerShell 自动处于 **`ConstrainedLanguage`** 安全模式（拦截任意 `.NET` 静态方法调用，放行标准 cmdlet）。
- **Stage C 专项深度核查与 Skills 复用落地（2026-12-07）**：
  - 完整结构审查 `%USERPROFILE%\.codex\config.toml`（零密钥输出）：旗舰模型与高思考强度配置完好未降级；唯一外部 `mcp_servers` 为 Desktop 内置捆绑的 `node_repl`（`startup_timeout_sec = 120`，保留不动）；项目白名单中**零 `\\wsl.localhost` 混挂**；`AGENTS.override.md` 不存在（无覆盖遮蔽）；
  - 已通过免管理员 NTFS Junction 将仓库 3 项实证 Skill（`windows-agent-preflight`、`wsl2-agent-preflight`、`windows-wsl-dual-track-routing`）零复制挂载至 `%USERPROFILE%\.agents\skills\`（与 DSH 共享标准用户目录）。
- **Stage D 方案 C 定位确认（2026-12-07，[`WINDOWS_GUI_WSL2_BACKEND_STUDY.md`](../WINDOWS_GUI_WSL2_BACKEND_STUDY.md) §二/§六）**：Codex Desktop `26.1201.5006.0` 完整保留于已 5/5 验通的 Windows 原生轨（`PS 7.6.10 LTS MSI` + `elevated` 沙箱 + `computer-use` + CC Switch 原生统计），暂不开启依赖 `/mnt/c` `automount=true` 且受 `#26149`/`#26766` 影响的全局 Desktop WSL 开关。
- **后续按需验证（待审批）**：升级 OS 至 `26100.9278+` 后复核 MXC（EXP-02 本机已于 2026-12-22 结项：全部历史上限 `14.66%` 达门槛，但 `2026-12-07` 之后仅 `3.97%` / 约 `$9/月`，故不启动第二步并保持默认；主力模型更换或长日志任务明显增多且近 30 天上限达 `10%` 时再考虑付费对比，见 [`ADR-010`](../decisions/ADR-010-exp02-codex-tool-output-token-limit.md)）。
