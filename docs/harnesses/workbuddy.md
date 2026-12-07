# 腾讯 WorkBuddy 专项优化方案（桌面客户端 + WorkBuddy Code CLI）

- **文档状态**：`Stage C WorkBuddy 5.12.3 实机配置审计与 Skills 复用已完成（2026-12-07）`
- **研究版本基准**：桌面端 `v5.11.4` / CodeBuddy Code CLI `v2.186.0`；**本机实测版本**：桌面端 **`5.12.3`**（WorkBuddy Code CLI：`not_installed`）
- **关联证据**：`EV-H13`、`EV-H14`、`EV-G01`、`EV-T06`、`EV-T07`

---

## 1. 架构与执行器摘要

- **双入口分工**：**桌面端**面向本地办公（WorkBuddy Office 预览窗、大 Markdown 分块加载）与 IM 远程触达；**WorkBuddy Code CLI（`codebuddy`）**面向终端研发（Node.js 版与 Native Binary Beta），内置 `MultiEdit`、原生 `LSP`、直读 PDF/图片/Notebook 的 `Read`、同轮最多 10 路只读并发及内置 `REPL`/`ptc` 模式。
- **Windows 默认 Shell 与切换能力**：
  - **桌面端**：截至 2026-12，官方系统设置文档与 Changelog **未公开底层 Shell 切换项及原生 WSL2 开关（证据缺口）**。
  - **Code CLI**：装有 Git Bash 时 Bash 与 PowerShell 并存（自动识别 PS 7+/5.1），官方提供 `CODEBUDDY_USE_POWERSHELL_TOOL=0`、`CODEBUDDY_CODE_GIT_BASH_PATH` 与 `CODEBUDDY_POWERSHELL_PATH`（注：参数存在属 A 级官方事实，实际效率收益待实测验证）。
- **原生 OS 沙箱**：`sandbox-cli`（Windows 后端限制写当前目录并保护 `.codebuddy/settings*.json`；Linux/WSL2 采用 `bubblewrap`，免 `socat`）。

---

## 2. L1 必做方案（严格限定为完全可逆项）

1. **桌面端升级与低噪设置（`EV-H13`）** `[Phase 1 清点后实施]`
   - 升级至 **`v5.11.4+`**（官方 Changelog 修复读取注册表阻塞主线程、异常退出进程残留与 CE 会话 MCP/Skill 丢失，并加入大 Markdown 分块加载）；
   - 日常单一任务按需关闭 `系统设置 → 智能体团队管理`（确需多角色并行协作时再打开）；每个任务启动前显式选定工作目录。
   - **重要边界**：桌面端“任务保留期限（60/90 天）”属于**不可逆数据留存决策**（见下方 L2），**不纳入完全可逆的 L1 必做**。
2. **Code CLI 防互踩与防越界配置（`EV-H13`、`EV-T06`）** `[先记录原值再实施]`
   - 若同机并存桌面端与 CLI，配置独立 `CODEBUDDY_CONFIG_DIR`（如 `%USERPROFILE%\.codebuddy-cli`）防止争夺默认 `%USERPROFILE%\.codebuddy`；
   - 配置 `CODEBUDDY_DISABLE_PARENT_MEMORY=1`（或 `settings.json` 设 `memory.parentDiscovery: false`）防误扫父目录无关记忆；
   - 按需配置 `CODEBUDDY_BASH_ASSISTANT_BUDGET_MS=15000` 让长命令温和转后台（参数存在为 A 级事实，具体阈值按工作流微调）；
   - **红线：严禁卸载 Git Bash**——缺失 Git Bash 会导致 `/enter-worktree`、`/leave-worktree` 及 Windows 全部 CLI Hooks 失效（Windows CLI Hooks 强制在 Git Bash 运行，调 Python 须显式写 `python3`）。
3. **沙箱与 MCP 纪律（`EV-H13`、`EV-T08`）**
   - CLI `settings.json` 保持 `sandbox.enabled: true`、`autoAllowBashIfSandboxed: true`（配合 `AcceptEdits` 模式）；严禁开启 `allowUntrustedFrontmatterHooks`；
   - 单 MCP 工具数 >30 时开启延迟加载（`--tools "default,NoDefer(mcp__...)"`）；
   - 全局守则放 `%USERPROFILE%\.codebuddy\CODEBUDDY.md`（项目内若同时存在 `CODEBUDDY.md` 与 `AGENTS.md` 会跳过后者，一般项目直接复用仓库根 `AGENTS.md`）。
4. **回退**：按修改前记录的原值还原用户环境变量（原未设则清空）及桌面端开关。

---

## 3. L2 可选方案（用户留存偏好与极简 A/B 定标项）

1. **桌面端任务保留期限（不可逆留存决策，由用户按合规/习惯自选，`EV-H13`）**：
   - 官方文档说明：将保留期由“永久”改为 **60 或 90 天**仅作用于设置之后新建的任务，期满会自动清理未保存到工作空间的对话记录，**把开关拨回“永久”无法恢复已被清理的历史记录**。因此是否启用完全由用户个人/团队数据留存策略决定。
2. **CLI Shell 锁定对照（`EV-H14`，严格单变量 EXP-03）**：
   - 对照 A（默认双 Shell 并存）vs 对照 B（**仅**设 `CODEBUDDY_USE_POWERSHELL_TOOL=0`，保持 Git Bash 路径与其他配置完全一致）；
   - 若希望继续保留双 Shell 但验证显式锁定 `CODEBUDDY_POWERSHELL_PATH`，单独另做一对对照，不与 EXP-03 混测。
3. **原生 `REPL` / `ptc` 模式批处理定标（`EV-H14`、`EV-T07`，EXP-04）**：
   - `v2.138.0+` 标准 REPL 可调内置工具与子代理，`v2.178.1+` 切换模式不重置模型与权限，`v2.155.0+` 打通 REPL 内层 `PreToolUse`；仅在跨多文件批量提取/质检任务中按 EXP-04 完整预设配对验证，日常单文件保持标准模式。
4. **只读 MCP 并发与长会话防 OOM**：自建无副作用只读 MCP 声明 `"annotations": { "readOnlyHint": true }` 解锁 10 路并发；超长会话可按需用 `NODE_OPTIONS=--max-old-space-size=8192`；长周期锁版本可设 `DISABLE_AUTOUPDATER=1`。

---

## 4. L3 进阶方案（WSL2 原生二进制 Daemon 与 OTel Traces）

1. **WSL2 原生二进制 CLI + `systemd` Daemon**：Windows 上除 `daemon start` 外普通 `--bg` 会随父 CLI 退出终止；WSL2 Linux 原生单文件二进制支持独立脱离、`bubblewrap` 沙箱（免 `socat`）、`codebuddy daemon install`（`systemd` 自拉起）与持久化 `CronCreate(durable: true)`。
2. **原生 OTel Traces 采集（`EV-G12`）**：仅支持 **`http/protobuf`（端口 `:4318`）**（勿配 gRPC），配 `CODEBUDDY_CODE_ENABLE_TELEMETRY=1`、`OTEL_TRACES_EXPORTER=otlp`、`OTEL_EXPORTER_OTLP_ENDPOINT=http://127.0.0.1:4318`、`OTEL_SEMCONV=agentlens`（Metrics/Logs 暂待官方后续补齐）。

---

## 5. 已知缺陷与证据缺口台账

| 主题 / 版本 | 现象与边界 | 观察版本与基准状态（2026-12） | 本机核查结论 |
|---|---|---|---|
| 桌面端底层 Shell & WSL 开关 | 官方系统设置文档与 Changelog 未公开 | **证据缺口（持续追踪）** | `[待观测]` |
| 桌面端 `v5.6.2` / `v5.9.4` / `v5.11.4` | 注册表阻塞、进程残留、CE MCP 丢失 | 已在 `v5.11.4` 及之前修复 | `[Phase 1 查当前版本]` |
| Windows CLI `--bg` 生命周期 | 除 `daemon start` 外普通 `--bg` 随父 CLI 退出终止 | 官方平台限制 | `[L3 后台走 WSL2]` |
| CLI Native Binary & Hooks | 仍标注 Beta 阶段 | Beta 演进中 | `[按需关自动更新]` |

---

## 6. 分阶段核查与验证（严格字段白名单，禁通配环境变量）

- **Phase 1 被动清点结果（2026-12-07，[`BASELINE_SNAPSHOT.md`](../BASELINE_SNAPSHOT.md)）**：
  - 安装入口：桌面端 **`5.12.3`**（高于 `v5.11.4` 基准，含 Appx `WorkBuddyShareTarget 5.12.3.0`）；WorkBuddy Code CLI（`codebuddy`）为 **`not_installed`**（故本机暂无双端配置互踩风险，亦暂无需触发 EXP-03）。
  - 配置白名单：`%USERPROFILE%\.codebuddy` 目录存在，`CODEBUDDY.md` 与 `settings.json` 均不存在；全部白名单环境变量（`CODEBUDDY_USE_POWERSHELL_TOOL`、`CODEBUDDY_DISABLE_PARENT_MEMORY`、`CODEBUDDY_BASH_ASSISTANT_BUDGET_MS`、`CODEBUDDY_CONFIG_DIR`）均 `unset`。桌面端 UI 内部设置当前记 `not_tested`。
- **Stage C `5.12.3` 实机目录与安全配置审计（2026-12-07，修正旧文档路径认知）**：
  - **重大实机路径发现**：WorkBuddy Desktop **`5.12.3`** 实际运行时配置与技能目录位于 **`%USERPROFILE%\.workbuddy\`**（而非仅面向 CodeBuddy Code CLI 的 `%USERPROFILE%\.codebuddy\`），内含 `settings.json`、`mcp.json`、`skills/`、`plugins/` 及个性化文件（`USER.md`/`MEMORY.md`/`SOUL.md` 等，未动用户私人内容）；
  - **安全与质量红线核查（全部健康）**：
    - `settings.json` 中 **`sandbox.orderedRules.file` 已内置并启用 148 条文件保护规则**（`presetVersion: 8`）；
    - **`enableModelOptimization = {"enabled": false}`**（未暗中降级模型能力，符合项目红线）；
    - `mcp.json` 为空 `{}`（无 30+ 工具重型常驻 MCP 负担）；内置办公插件（docx/pptx/sheetagent/xmind 等）按需开启，`find-skills` / `finance-data` / `wecom-unified` 处于关闭态；
  - **Skills 零复制复用**：已通过免管理员 NTFS Junction 将 `windows-agent-preflight` 与 `wsl2-agent-preflight` 挂载至实际生效目录 **`%USERPROFILE%\.workbuddy\skills\`**。
- **后续按需验证**：本机未安装 CodeBuddy Code CLI，暂无需触发 EXP-03；如未来安装 CLI，切记设独立 `CODEBUDDY_CONFIG_DIR` 并保留 Git Bash。
