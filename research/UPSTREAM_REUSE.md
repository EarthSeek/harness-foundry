# 上游成果复用清单（Upstream Reuse Registry）

本项目严格遵循**“不重复造轮子、只建 EarthSeek 团队薄层（Compatibility & Practices Layer）”**原则（见 [`ADR-001`](../docs/decisions/ADR-001-project-positioning-thin-layer.md)）。在开发任何诊断脚本、实验框架、配置文件或行为约束前，必须先核对本清单，优先复用成熟开源项目、官方原生能力与已有公开实证。

---

## 1. 成熟开源项目与上游仓库评估

| 上游项目 | 许可 / 性质 | 核心能力与现状（截至 2026-12） | 本项目复用策略 | 明确不做的事 |
|---|---|---|---|---|
| **[`LittleMeHere/agent-shell-context-bench`](https://github.com/LittleMeHere/agent-shell-context-bench)** | MIT / 预注册受控基准框架 | 已实现 Claude Code、Codex、Antigravity CLI adapter 与 Windows PS 5.1 / PS 7（锁定 7.6.2）/ WSL2 / Linux / macOS 环境适配器，含 14 类任务、不可变日志与统计分析方法；**但目前仍为 `pre-registered`，正式数据尚未发布**。 | **Upstream Benchmark Reference**（先引用方法学、任务定义与日志格式；若后续确需运行规模化 DSH/ZCode/WorkBuddy 或 PS 7.7 对照实验，再评估向上游提 PR 或维护薄 fork）。 | **暂不立刻 fork**；**严禁**把该仓库当成“已证明 Windows 比 Linux 差”的现成结论来源；**不自研**新的通用 Agent Benchmark 框架。 |
| **[`AlexDo96/agentic-workstation-optimizer`](https://github.com/AlexDo96/agentic-workstation-optimizer)** | MIT / Windows 综合调优工具包 | 覆盖 Windows 10/11 硬件、电源、网络（NIC/Nagle）、NTFS 8.3/LastAccess、GPU HAGS、RAM trimming 等大量系统 tweak，具备只读检查与 backup/rollback 文档规范。 | **仅借鉴设计模式**（只读诊断前置、备份/回滚契约、清晰文档结构）。 | **不 fork、不引入依赖、绝不将其系统/网络/注册表/GPU tweak 纳入本项目 L1/L2**（风险面远超 Agent 执行优化目标）。 |
| **[`MicrosoftDocs/PowerShell-Docs` (`startup-performance.md`)](https://github.com/MicrosoftDocs/PowerShell-Docs/blob/main/reference/docs-conceptual/dev-cross-plat/performance/startup-performance.md)** | 官方文档 | 将 PowerShell 启动分解为进程创建、SessionState 初始化、Profile 加载、PSReadLine、模块缓存与离线签名验证，提供官方 `-NonInteractive`/`-NoProfile` 隔离诊断路径。 | **直接作为全局诊断规范上游**：本项目 L1 只读自检直接遵循官方排查路径。 | **不自研**复杂的 PowerShell 启动剖析器。 |
| **`ripgrep` (`rg`) / `fd` / `uv` / `ast-grep` / `sccache`** | 成熟开源 CLI 工具（MIT / Apache-2.0） | 分别解决文件检索、目录遍历、Python 包管理与虚拟环境、结构化 AST 查询、C/C++/Rust 编译缓存。 | **直接采用官方发布版本**纳入 Windows 全局 L1（`rg`/`fd`）与 L2/L3（`uv`/`ast-grep`/`sccache`）。 | 不编写自定义文件搜索或文本扫描包装脚本。 |
| **[`farion1231/cc-switch`](https://github.com/farion1231/cc-switch)** | 开源多端配额/用量工具 | 支持免代理直读本地 JSONL/SQLite 会话日志与多供应商切换；但存在 `#9719`、`#6975`、`#8205`、`#3784` 等已知陷阱。 | **复用其免代理 JSONL 统计能力**辅助个人账单追踪，同时将 4 项已知缺陷排雷纳入 L1 体检。 | 不自建多 Agent 统一计费后台；不使用其高风险 OAuth 反代接管。 |
| **[`agentskills.io`](https://agentskills.io) & [`vercel-labs/skills`](https://github.com/vercel-labs/skills) (`npx skills`)** | Linux Foundation AAIF 开放标准 / MIT CLI | 统一 `SKILL.md`（YAML frontmatter + 渐进披露）与 `.agents/skills/` 单一规范目录，原生支持 Codex / Antigravity / DSH，并可通过 `npx skills` 或 Windows 免管理员 NTFS Junction 跨 Claude Code / ZCode / WorkBuddy 零复制复用。 | **直接采用作为本项目可复用 Agent Skills 标准与分发通道**（[`ADR-005`](../docs/decisions/ADR-005-cross-harness-agent-skills-standard.md)）。 | **不自造 Skill 格式或安装器**；不在仓库内为六款 Harness 复制多套重复 Skill 目录；不预设计复杂 Skill 体系。 |

---

## 2. 六款 Harness 与操作系统官方原生能力复用（优先于第三方插件）

| 能力领域 | 直接复用的官方原生能力 | 替代掉的脆弱/低效方案 |
|---|---|---|
| **Windows 进程隔离沙箱** | Codex **MXC**、Antigravity **AppContainer**、WorkBuddy **sandbox-cli**；WSL2 内统一 **bubblewrap (`bwrap`)** | 替代关闭沙箱（Turbo / `danger-full-access`）或未经审计的第三方社区沙箱插件 |
| **本地文件与代码定位** | 内置 `Read`/`Edit`/`MultiEdit`/`apply_patch`/`Grep` + 官方低 Schema 原生 **LSP 插件**（Claude Code `pyright-lsp`/`clangd-lsp`、WorkBuddy 内置 LSP） | 替代常驻 30+ 工具的重型图谱 MCP（如 36 工具 Serena）和反复调用 `Get-ChildItem`/`Select-String` |
| **批量/高扇出编排** | Codex 默认 `code_mode_host`、DSH 原生 **PTC**、WorkBuddy CLI 原生 **REPL/ptc**、Claude Code 实验性 Code Mode、Antigravity `/run-workflow`、ZCode `/workflow`（`.dwf.ts`） | 替代外部第三方编排代理、手写多轮 Shell 循环与输出摘要钩子 |
| **上下文与缓存保活** | 原生 `/rewind`、`/btw`、`/compact <focus>`、`/usage`、`/context`、MCP **Tool Search / Lazy Loading**、`tool_output_token_limit` / `tool-result-pruner` | 替代 RTK / Headroom / Caveman 等有损 CLI 压缩代理与过早自动压缩 |
| **多 Agent 并行隔离** | 原生 **Git Worktrees**（`git worktree`、Codex `/worktree`、Claude `--worktree`、WorkBuddy `EnterWorktree`）+ Git 原生 `fsmonitor`/`untrackedCache`/`fscache` | 替代多 Agent 共享工作目录或手工复制仓库目录 |
| **性能与故障诊断** | Microsoft PowerShell 官方排查指南、Claude Code/Codex/WorkBuddy 原生 **OTel**、Windows 内置 **ETW (`logman`/`wpr`)**、Linux `pidstat`/`strace`/`/proc/vmstat` | 替代自研重型多 Agent APM 监控平台 |

---

## 3. 可直接复用的外部实证成果（避免重复开展已知答案的实验）

以下外部公开研究与大样本工程审计已给出清晰证据，本项目直接引用其结论与证据边界，不再重做同等规模重复实验：

1. **HarnessTax（`arXiv:2612.05657`，7,092 次评测）**：Prompt Cache 主导成本、子 Agent 成本放大（3.0×–14.2×）、过早压缩（64.8K）致成功率跌 24.4 pp、原生 2,000-Token 截断降本 14%–26%。
2. **PointFive（`arXiv:2607.12161`，2,848 次主分析） & JetBrains SkillsBench（425 组配对 A/B）**：不将有损 CLI 输出压缩代理作为通用降本方案推荐（PointFive 实测 `RTK-ML` 净费用反涨 `+6.8%`、`Headroom` 反涨 `+48.4%`，原版 `RTK` 为 `-2.7%` 且置信区间跨零、统计不显著，`EV-T02`）。
3. **ETH Zurich（`arXiv:2602.11988v3`）、Lulla et al.（`arXiv:2601.20404`）、Xu & Wu（`arXiv:2610.30571`）、Jaroslawicz et al.（`arXiv:2507.11538`）**：确立极简指令文件原则与“代码优先于文档”一句话防毒化铁律。
4. **BFCL v4 PTC 研究（`arXiv:2608.06370`）**：划定 PTC 高扇出收益区与单步查询/弱模型退化红线。
5. **Google Antigravity 324 会话 Windows 审计（Google AI Developers Forum `#207027` / `#206971`）**：量化 Windows PS 5.1 试错、`ExecutionPolicy` 拦截、缺少 `rg`/`fd` 与同步安全审查耗时（注意单机单 Harness 边界）。
6. **Microsoft Learn 官方文档**（PowerShell Lifecycle / Windows Install / Startup Performance、WSL Filesystems、ReFS Dev Drive）：作为版本生命周期、封装差异与跨 9P 边界的 A 级事实基准。

---

## 4. 明确拒绝复用的高风险/反效果项（P3 排雷）

- **第三方 CLI 输出压缩代理**：RTK、Headroom、Caveman 等（多源证伪，反增账单或重查轮次）。
- **脆弱的非官方 Windows→WSL 劫持脚本**：如 `subst W:` + `.bash_profile` 劫持转发、WSLg 硬装 Linux Electron 客户端、未审计的 DSH 第三方沙箱替换插件。
- **高风险系统底层魔改**：关闭 Defender（`fsutil devdrv /disallowAv`）、关闭 CPU 侧信道缓解（`mitigations=off`）、关闭沙箱（Turbo / `danger-full-access` / `--dangerously-skip-permissions`）、修改 NIC/注册表/电源等无关系统 tweak。
