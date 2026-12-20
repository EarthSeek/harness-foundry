# 主线二：七款 Harness 专项优化总览与横向兼容矩阵

本目录按 Harness 独立建档，统一遵循 **L1 必做 / L2 可选 / L3 进阶** 结构。证据等级与版本窗口统一维护在 [`research/EVIDENCE_LEDGER.md`](../../research/EVIDENCE_LEDGER.md)；各专项文档负责动作、前提条件、回退方法及 Phase 1 被动清点 / Phase 1.5 主动探测清单。

> **状态声明**：截至 2026-12-20，已完成全部七款 Harness（**Codex / Antigravity / DSH / WorkBuddy / OpenCode / ZCode / Claude Code**）的通用配置审计、断继承 ACL 加固与跨端零复制 NTFS Junction Skills 挂载（按被动审计原则，自动化脚本不自动拉起交互式付费 CLI，Claude Code 为静态配置验证，ZCode 运行态如实标注未验证）。全线严守“不降低模型等级与思考强度”红线（`C-09`）。

---

## 七款 Harness 横向全景对照（2026-12 实证基准）

| Harness | 专项档案 | Windows 默认执行器 | 原生切换执行 Shell | Windows 原生 OS 沙箱 | 原生批量编排 / PTC | WSL2 协同形态 | 关键 L1 止血与核查焦点 |
|---|---|---|---|---|---|---|---|
| **OpenAI Codex** | [`codex.md`](./codex.md) | `unified_exec`（`rust-v0.174.0` 已处理 Win 沙箱与 MXC）+ PowerShell | 暂不支持切 Git Bash（UI 终端设置不影响 Agent） | **MXC**（Win11 24H2 `26100.9278+` / 25H2 `26200.9278+`；CLI/Desktop 默认偏好不同） | `code_mode_host` 默认启用，独立 `code_mode` 默认关 | 推荐 WSL 内独立 CLI（避开 Desktop WSL `/mnt/c` 9P 慢扫） | 禁混挂 `\\wsl.localhost`、核查 `pwsh` 路径与配置层、子代理并发限流、新旧权限不混用 |
| **Google Antigravity** | [`antigravity.md`](./antigravity.md) | PowerShell（审计中常落入 PS 5.1） | 不支持（切 Git Bash 易触发 `#123426` 假死） | **AppContainer**（Win11 24H2 含 2026-08+ 更新） | `/run-workflow`（Python 编排，沿用用户模型等级） | App `v2.33+` **SSH Remote** 连 WSL2 | 装 `rg`/`fd` 替代慢 PS 搜索与 `git grep`、Default/Auto + 添加防误删 `regex:` 拒绝规则、`/compact <focus>` |
| **Anthropic Claude Code** | [`claude-code.md`](./claude-code.md) | Git Bash + PowerShell 工具双暴露 | **支持**（`CLAUDE_CODE_USE_POWERSHELL_TOOL=0` 禁 PS 工具） | **不支持**（仅 WSL2 支持 `bubblewrap + socat`，且仅包 Shell） | 实验性 JS Code Mode（仅交互 CLI，v2.1.323+） | 官方 Desktop WSL 会话（功能受限）或 WSL 原生 CLI | 先核实工具链与 `#81519` 快照症状（原测于 `2.1.220`）再按条件禁 PS 工具与补 `.bashrc`；严守缓存 |
| **DeepSeek Harness (DSH)** | [`deepseek-harness.md`](./deepseek-harness.md) | 一次性 `dsh-tool-pwsh`（`minimal` 为持久化 pwsh） | 可改配置，但 Win ACL 沙箱下切 Bash 易崩 | `dsh-sandbox-windows-acl`（受预览版宿主与令牌环境影响） | **原生一等 PTC 预设**（TS / Node） | WSL2 原生跑 `dsh web`（Win 浏览器访问）或 `0.2.3-alpha.4` SSH 插件 | 禁用 `minimal`、结合版本/宿主/预设/沙箱与日志条件排查 `0xC0000142`、大仓排数据目录、绝不靠降级 PS 绕过 |
| **智谱 ZCode** | [`zcode.md`](./zcode.md) | 自动选择（有 Git Bash 优先，否则 CMD） | **支持（GUI 原生）**：集成终端 Shell 直接控 Agent 执行器 | 无原生 OS 内核沙箱（依赖权限档 + 白名单 + Hooks） | `/workflow`（`.dwf.ts` 编排，沿用用户模型等级） | 官方内置 **WSL/SSH/Docker 远程开发**（与本地轨互补） | 升 `v3.18.2+`、开增强 Find/Grep；非 ASCII 用户名作排障线索，实测触发 Exit 127（`#466` 原测于 `3.10.2`）再切 CMD |
| **腾讯 WorkBuddy** | [`workbuddy.md`](./workbuddy.md) | 桌面端未公开；CLI 装有 Git Bash 时 Bash+PS 并存 | 桌面端不可切；**CLI 支持**（`CODEBUDDY_USE_POWERSHELL_TOOL=0` 等） | `sandbox-cli`（Win 后端 / Linux `bwrap`，免 `socat`） | CLI 内置 **REPL / `ptc` 模式** + 异步 Workflow | 无桌面端一键委派；WSL2 内装 Linux 原生二进制 CLI | 桌面端升 `v5.11.4+`、清理意外 `skillOverrides`、核查进程内 Token 边界、仅维护 `AGENTS.md` |
| **OpenCode** | [`opencode.md`](./opencode.md) | PowerShell（`~/.config/opencode/opencode.jsonc` 设 `"shell": "pwsh"` 绑定 7.6.10 MSI） | **支持**（`opencode.jsonc` 配置 `shell`） | 宿主用户级执行（无 Win 内核沙箱；子进程 0 Token 泄漏） | 子代理与多会话工具流 | 支持 WSL2 Linux CLI 或受信任本机 Windows 执行 | 设 `"shell": "pwsh"`、放版本自适配 `C:\Tools\bin\opencode.cmd`、挂载 `~/.agents/skills/`、注意 CP936 控制台输出编码 |
