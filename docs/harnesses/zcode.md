# 智谱 ZCode 专项优化方案（Windows ADE 桌面端 + WSL/SSH 远程开发）

- **文档状态**：`Stage C + Stage D 方案 B（Ubuntu-ZCode 只增不改 CLI 底座与 Skills 复用）均已完成验收（2026-12-07）`
- **研究版本基准**：Desktop `v3.18.2`；**本机实测版本**：Desktop **`4.1.2`**（`D:\ZCode\ZCode.exe`，PE `4.1.2.11125`，高于研究基准一个大版本；独立 CLI：`not_installed`）
- **关联证据**：`EV-H11`、`EV-H12`、`EV-G06`、`EV-T06`、`C-09`

---

## 1. 架构与执行器摘要

- **双轨互补入口**：闭源 Electron 桌面端 ADE（官方尚无正式独立终端 `zcode` CLI 分发通道，`#444`），同时支持 **Windows 本地项目轨**与官方内置 **Remote Development（WSL / SSH / Docker）远程轨**，两轨按项目域互补使用。
- **Windows 默认执行器与原生切换**：自动选择（检测到 Git Bash 优先，否则 CMD）；**支持 GUI 原生切换**（`设置 → 常规 → 集成终端Shell` 直接控制 Agent 执行器，右侧 UI 终端面板不受影响，`#224`）。
- **安全边界**：Windows 本地**无原生 OS 内核沙箱**，依赖三档 UI 权限确认 + 命令前缀白名单 + Hooks；**终端命令引发的改动不受“撤销文件变更”保护**，高风险操作前须先 Git 提交。

---

## 2. L1 必做与条件化方案（收窄个案范围，严守不降思考强度红线）

1. **升级客户端与运行库核查（`EV-H11`）** `[Phase 1 清点后实施]`
   - 升级至 **`v3.18.2+`**（官方说明修复部分无钥匙串环境及新账号登录问题）；
   - 确认 Windows 开启系统时间自动同步（时钟偏差 >5 分钟易致登录卡死），并核实 `vcruntime140.dll` 存在；
   - 核实 BigModel 端点不混用（Coding Plan 与按量资源包端点不同；勿将免费 Start Plan 接入第三方客户端）。
2. **启用“增强 Find 和 Grep”并部署全局守则（`EV-H11`、`EV-T06`）**
   - 开启 `设置 → 行为与工具 → 增强 Find 和 Grep`（注意 Windows 上仅替换 `grep`，`find` 仍留系统原生命令，故仍配合全局 `fd`）；
   - 极简全局守则写入 `%USERPROFILE%\.zcode\AGENTS.md`（ZCode 仅拼接全局与工作区根两份 `AGENTS.md`，不扫子目录、不展开 `@import`、不读 `CLAUDE.md`）；
   - 只读代码调研优先使用内置 **`@Explore`**（纯只读且默认 `injectAgentsMd: false`，轻量减负而不降低模型能力）。
3. **条件化 Shell 选型与 `#466` 排障（收窄适用范围，`EV-H11`）**
   - **证据边界**：`#466`（中文路径在 Git Bash 下触发 Exit code 127）的原复现环境为 **Windows 10 + ZCode `3.10.2` + Git Bash**。本机 `$env:USERPROFILE` 含非 ASCII 仅作为**排障线索**，不能单独证明 `v3.18.2+` 必然触发；
   - **条件方案**：英文路径或未出现 127 时可直接使用 Git Bash（若使用 `.sh` 插件钩子遇 `#335` 4.3–6.1s WSL 冷启，再按 `G-L2-1` 排查 `where.exe bash`）；**仅在相符环境下实际复现 Exit code 127 时**，在 `集成终端Shell` 切换为 **CMD 并彻底退出托盘重启 ZCode**（复杂文本任务走 `python -X utf8`）。
   - **回退**：记录原选项，回退时将 `集成终端Shell` 拨回原值（如`自动选择`）并重启。
4. **自建 Hook 稳定性**：优先无 Shell 的 **`process` 模式**（避开 `#441` 闪窗），定期抽查 `%USERPROFILE%\.zcode\cli\log\zcode-YYYY-MM-DD.jsonl` 防单条错误 Hook 静默禁用整段 Hooks（`#32`/`#975`）。

---

## 3. L2 可选方案（独立评估的偏好配置与单层工作流）

1. **上下文窗口与工作区记忆（用户偏好，独立评估，不强绑 L1）**：
   - GLM-5.4 虽支持 1M 上下文，官方提供 500K 平衡配置建议（Coding Plan 下按 1.5× 额度折算）；是否设为 `500000` 及是否关闭 `设置 → 记忆 → 工作区记忆`，由用户按任务上下文深度与记忆需求独立选择；
   - **严守核心红线（`C-09`）**：**不建议为省额度通过 `Ctrl+T` 临时调低思考强度**，保持用户已选的模型等级与思考强度。
2. **单层 Sub-agents 与 `/workflow` 动态工作流（不降级子代理模型，`C-09`）**：
   - ZCode 结构上禁止子智能体嵌套；自定义 `.zcode/agents/` 时通过**收窄工具白名单**与设 `maxTurns` 控制开销（`/reload` 热生效）；
   - 使用 `/workflow`（`.dwf.ts`）做多阶段批处理时，通过**收敛并发数（如将自动 4–16 并发收至 2–4）与拆分只读/写边界**控速防冲突，**子代理默认沿用用户已选模型等级与思考强度**（不以切换轻量 Flash 模型作为默认降本手段）。
3. **闲时任务（Idle Tasks）与目标模式（`/goal`）**：适合非实时大规模体检与多步验收闭环（注意定时/闲时任务仅支持本地项目，不支持远程/WSL）。

---

## 4. L3 进阶方案（WSL 远程开发 + 内存回收 + 观测 Hooks）

1. **官方 WSL2 远程开发轨道 + 退出内存回收（`EV-H12`）**：大仓库与 Linux 科研项目通过 `远程设备 → WSL`（指定普通非 root 用户）操作 `/home/<user>/...` ext4，支持单向配置同步与关窗续跑（SSH 跳板机先用 `ssh -L` 建本地转发）。针对 `#1303`（内部建单 `R3-ISSUE-026` 退出后滞留 1.55–1.81 GB 内存），确认无活跃后台任务后执行 `wsl -d <Distro> --exec bash -lc '~/.zcode/server/bin/zcode stop --json'` 回收内存。
2. **无头定时避坑与异步观测 Hooks（`EV-H12`、`EV-G12`）**：无头 CLI 存在 ~2 小时凭据过期（`#1371`），避免用于超 2 小时无头批跑；无公开原生 OTel 出口，可结合内置“使用统计”与异步 `PreToolUse`/`PostToolUse` 钩子写本地 JSONL（调试日志禁写 stdout）。

---

## 5. 已知缺陷与版本状态台账

| Issue / 来源 | 现象与边界 | 观察版本与基准状态（2026-12） | 本机核查结论 |
|---|---|---|---|
| `zai-org/feedback#466` | 中文路径下用 Git Bash 报 Exit code 127 | **原复现于 Win10 + `3.10.2`**；Open | `[仅作排障线索，复现再切 CMD]` |
| `zai-org/feedback#335` / `#441` | `.sh` 钩子误调 `System32\bash.exe` 致冷启 WSL；命令模式闪窗 | Open | `[查 PATH + process Hook]` |
| `zai-org/feedback#1303` | 退出后 WSL 守护进程滞留 1.55–1.81 GB 内存 | 内部建单 `R3-ISSUE-026` 待修 | `[L3 退出跑 zcode stop]` |
| `zai-org/feedback#1371` | 无头 CLI 约 2 小时凭据过期掉线 | Open | `[避开超 2h 无头批跑]` |
| `zai-org/feedback#32` / `#975` | 单条错误 Hook 配置静默禁用整段 Hooks | 需查日志排查 | `[静态查既有日志]` |

---

## 6. 分阶段核查与验证

- **Phase 1 被动清点结果（2026-12-07，[`BASELINE_SNAPSHOT.md`](../BASELINE_SNAPSHOT.md)）**：
  - 安装入口：Desktop **`4.1.2`**（`D:\ZCode\ZCode.exe`，已大幅领先 `v3.18.2` 基准）；独立 CLI `not_installed`；WSL 静态注册元数据中已存在 `Ubuntu-ZCode`（v2）。
  - 环境与日志白名单：`$env:USERPROFILE` `ascii_only = true`（无 `#466` 中文用户名排障线索）、`vcruntime140.dll` 存在、`%USERPROFILE%\.zcode\AGENTS.md` 缺失；近 3 份日志（`2026-12-03`~`12-05`）Hook 报错匹配数为 **`0`**；`where.exe bash` 首项为 `C:\Windows\System32\bash.exe`（若使用 `.sh` 钩子需留意 `#335` 线索）。GUI 内部设置当前记 `not_tested`。
- **Stage C `4.1.2` 实机配置深度审计与 Skills 复用（2026-12-07）**：
  - **配置体系升级核实**：ZCode `4.1.2` 配置文件位于 **`%USERPROFILE%\.zcode\v2\setting.json`**（并含 `.zcode\cli\config.json` 与托管 WSL2 盘 `Ubuntu-ZCode`）；
  - **关键开关实机状态（零修改用户个人偏好）**：`nativeSearchEnhancementsEnabled = True`（“增强 Find 和 Grep”**已开启**，满足 L1 项 2）、`terminalInheritSystemProfile = True`（本机 0 份 PS Profile 故无冷启负担；若团队成员有重型 PS Profile 可按需关闭）、`memoryEnabled = True`、`closeToTrayOnWindows = True`、`agentAlwaysBackgroundEnabled = True`、`toolSearchMode = off`；`%USERPROFILE%\.zcode\AGENTS.md` 已于 P2-08 落盘；
  - **Skills 零复制复用**：已通过免管理员 NTFS Junction 将 `windows-agent-preflight`、`wsl2-agent-preflight` 与 `windows-wsl-dual-track-routing` 挂载至 `%USERPROFILE%\.zcode\skills\`。
- **Stage D 方案 B 落地验收（2026-12-07，[`WINDOWS_GUI_WSL2_BACKEND_STUDY.md`](../WINDOWS_GUI_WSL2_BACKEND_STUDY.md) §六）**：
  - 在零改动 `Ubuntu-ZCode` `/etc/wsl.conf` 与 `/home/glm/.zcode/`、完整保护既有 `AI-Usage\ZCode-WSL` CC Switch 统计的前提下，补齐 `rg 14.1.0`、`fd 9.0.0`（+ `/usr/local/bin/fd`）、`jq 1.7`、`sqlite3 3.45.1`、`.ripgreprc` 与 Git `untrackedCache`/`quotepath`（W-08），并只读复核 `model_usage = 2,483` 行完好。
