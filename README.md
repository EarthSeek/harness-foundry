# Windows AI Agent Execution Optimization

> **EarthSeek 团队长期维护的 Windows AI Agent 兼容与实践薄层（Windows AI Agent Compatibility & Practices Layer）**

本项目旨在系统提升 Windows 环境下多款 AI Agent Harness 的实际执行效率，减少 PowerShell 语法与编码试错、命令启动/沙箱失败、重复调用、无效 Token 消耗与人工干预，同时**严守三项底线：不降低模型能力、不牺牲任务质量、不削弱安全隔离边界**。

- **项目定位**：实证驱动、持续迭代的团队工程实践、兼容性证据库与**可复用跨 Harness Agent Skills 沉淀库**（[`ADR-001`](docs/decisions/ADR-001-project-positioning-thin-layer.md)、[`ADR-005`](docs/decisions/ADR-005-cross-harness-agent-skills-standard.md)）。
- **明确非目标**：不是一次性研究报告；不是自研通用 Agent 优化框架、Skill 包管理器或 Benchmark 平台（优先复用成熟开源项目与官方原生能力，见 [`research/UPSTREAM_REUSE.md`](research/UPSTREAM_REUSE.md)）。
- **长期演进主线**：`Windows 全局优化（已完成）` → `WSL2 公共基础环境完善` → `六款 Harness 针对性优化` → `Windows 与 Linux 执行环境优势互补探索`；各阶段经过实证的高效执行经验将**渐进沉淀为 `.agents/skills/` 下的可复用 Agent Skills**（遵循 `agentskills.io` 开放标准，单一事实源、跨端复用、拒绝预造复杂体系）。
- **当前阶段**：`Stage A（Windows 全局优化闭环）与 Stage B（WSL2 公共基础环境优化 + Windows/WSL2/9P 同语料实证）已完成；已确立跨端 Agent Skills 规范并沉淀 2 项零写入实证 Skill；准备进入 Stage C（六款 Harness 针对性深度优化）`（实时状态见 [`STATUS.md`](STATUS.md)）。

## 团队成员与 AI Agent 快速入口

- **Windows 成员升级改造一站式手册（先自检 → L1 必做 / L2 可选 / L3 进阶 / P3 排雷）**：[`docs/TEAM_UPGRADE_GUIDE.md`](docs/TEAM_UPGRADE_GUIDE.md)
- **WSL2 公共基础环境优化与 Windows / Linux 实证对照**：[`docs/wsl2-foundation/README.md`](docs/wsl2-foundation/README.md)
- **高效率、高质量、省 Token 的多 Agent 协作体系规范**：[`docs/AGENT_COLLABORATION_SYSTEM.md`](docs/AGENT_COLLABORATION_SYSTEM.md)
- **跨 Harness 可复用 Agent Skills 指南与零复制复用矩阵**：[`docs/SKILLS.md`](docs/SKILLS.md) · [`windows-agent-preflight`](.agents/skills/windows-agent-preflight/SKILL.md) · [`wsl2-agent-preflight`](.agents/skills/wsl2-agent-preflight/SKILL.md)
- **本机实测基线、落地回退记录与 Phase 3A/3B 实证报告**：[`docs/BASELINE_SNAPSHOT.md`](docs/BASELINE_SNAPSHOT.md) · [`docs/PHASE2_ROLLOUT_LOG.md`](docs/PHASE2_ROLLOUT_LOG.md) · [`docs/PHASE3A_EMPIRICAL_REPORT.md`](docs/PHASE3A_EMPIRICAL_REPORT.md)

---

## 核心架构：双主线 × 三级分层（L1 / L2 / L3）

项目基于四份深度研究资产的交叉核验与冲突裁定（[`ADR-002`](docs/decisions/ADR-002-dual-track-l1-l2-l3-taxonomy.md)），形成**两条优化主线**与**三级推荐体系**：

1. **主线一：Windows 全局优化** — [`docs/windows-global/README.md`](docs/windows-global/README.md)
   - 覆盖只读基线自检、UTF-8 编码、现代 CLI 检索（`rg`/`fd` & `.ripgreprc`）、Git 本地缓存、ExecutionPolicy、精简跨端执行守则、CC Switch 体检、PowerShell 7.6/7.7 专项跟踪，以及进阶期的 Dev Drive、WSL2 双轨边界、Worktree 并发与轻量化观测。
2. **主线二：六款 Harness 专项优化** — [`docs/harnesses/README.md`](docs/harnesses/README.md)

| Harness | 专项文档 | 当前状态 | 核心关注焦点 |
|---|---|---|---|
| **OpenAI Codex** | [`docs/harnesses/codex.md`](docs/harnesses/codex.md) | Phase 1 已清点（Desktop `26.1201.5006.0`） | OS `26100.4652` 低于 MXC 门槛（保 `elevated`）、子代理限流、禁混挂 `\\wsl.localhost` |
| **Google Antigravity** | [`docs/harnesses/antigravity.md`](docs/harnesses/antigravity.md) | Phase 1 已清点（App `2.35.1`） | 补装 `rg`/`fd` 替代 PS 5.1 慢搜、`/compact <focus>`、添加防误删 `regex:` deny |
| **Anthropic Claude Code** | [`docs/harnesses/claude-code.md`](docs/harnesses/claude-code.md) | Phase 1 已清点（CLI `2.1.327`） | 核实 `#81519` 症状后按需补 `.bashrc` / 禁 PS 工具、Prompt Cache 保活 |
| **DeepSeek Harness (DSH)** | [`docs/harnesses/deepseek-harness.md`](docs/harnesses/deepseek-harness.md) | Phase 1 已清点（CLI `0.1.1-rc.2` / Desktop `0.14.0`） | 先核实版本跨度与 `--dump-config` 剪枝状态、禁 `minimal`、条件排查 `0xC0000142` |
| **智谱 ZCode** | [`docs/harnesses/zcode.md`](docs/harnesses/zcode.md) | Phase 1 已清点（Desktop `4.1.2`） | 英文路径无 `#466` 线索、近 3 日 Hook 日志 0 报错、补全局守则与 WSL 内存回收 |
| **腾讯 WorkBuddy** | [`docs/harnesses/workbuddy.md`](docs/harnesses/workbuddy.md) | Phase 1 已清点（Desktop `5.12.3`，CLI 未装） | 暂无双端配置冲突、确认桌面端“智能体团队”开关（保留期移 L2 自选） |

### 三级分层与排雷口径

- **L1 必做（Baseline）**：证据充分（A/B 或高确定性 C+）、保留 Windows 原生体验、极低风险、全部可逆的止损与防试错基线。
- **L2 可选（Scenario-driven）**：视具体仓库规模、批处理需求或本机检查结果按需启用（如原生 LSP、PTC/Code Mode、ReFS Dev Drive、输出截断定标、`promptCacheTtl: "1h"`）。
- **L3 进阶（Power-user & Engineering）**：面向重度多 Agent 并发、Linux 科研计算与长期观测（WSL2 ext4 算存同域、Git Worktree 并发与共享缓存、`.wslconfig` 调优、轻量本地 OTel + ETW 诊断、Behavioral Skills & Fail-Closed Hooks）。
- **P3 反模式排雷（Explicitly Excluded）**：已被多源实证证伪或破坏安全的做法（如 RTK/Headroom/Caveman 有损压缩代理、过早压低自动压缩阈值、关闭沙箱/Turbo 模式、混挂 `\\wsl.localhost`）。

---

## 专项开放研究：PowerShell 7.6 LTS vs 7.7 STS

针对“PowerShell 7.6 LTS 与 7.7 STS 的版本、安装形态（MSI / MSIX / ZIP）与六款 Harness 兼容性”，本项目**严格不预设结论**（[`ADR-003`](docs/decisions/ADR-003-powershell-7.6-vs-7.7-open-investigation.md)）。详见专题追踪文档：[`research/topics/powershell-7.6-vs-7.7.md`](research/topics/powershell-7.6-vs-7.7.md)。

---

## 仓库目录导览

```text
.
├── README.md                    # 项目总览与导览（本文件）
├── AGENTS.md                    # 跨 Agent 项目工作规范（<100 行，冷启动必读）
├── CLAUDE.md                    # 极简 @AGENTS.md 桥接文件（适配 Claude Code）
├── .gitattributes               # 保护 research/raw/** 免受 CRLF 转换破坏 SHA-256
├── .agents/
│   └── skills/                  # 跨 Harness 可复用 Agent Skills 单一事实源（agentskills.io）
│       ├── windows-agent-preflight/  # 实证 Skill #1：Windows 零写入自检
│       └── wsl2-agent-preflight/     # 实证 Skill #2：WSL2 零写入自检
├── ROADMAP.md                   # 长期演进路线图与分阶段实施计划
├── STATUS.md                    # 实时任务进度、阻塞项与会话交接日志
├── research/
│   ├── INDEX.md                 # 四份研究报告谱系、9 处冲突裁定与 7 项缺口
│   ├── EVIDENCE_LEDGER.md       # A/B/C/D 分级跨报告证据台账
│   ├── UPSTREAM_REUSE.md        # 开源项目、官方能力与外部实证复用清单
│   ├── topics/                  # 专题开放研究（如 PowerShell 7.6 vs 7.7）
│   ├── raw/                     # 不可变原始研究档案与 SHA-256 清单（MANIFEST.md）
│   └── derived/                 # 原始非 Markdown 档案的无损可读渲染版（R4）
├── docs/
│   ├── TEAM_UPGRADE_GUIDE.md       # 团队 Windows 成员一站式升级改造手册（L1/L2/L3/P3）
│   ├── AGENT_COLLABORATION_SYSTEM.md # 高效高质量省 Token 多 Agent 协作体系规范
│   ├── SKILLS.md                   # 跨 Harness Skills 发现矩阵、零复制复用与渐进准入标准
│   ├── BASELINE_SNAPSHOT.md        # Phase 1 本机纯被动脱敏基线快照
│   ├── PHASE2_ROLLOUT_LOG.md       # Phase 1.5 核查与 Phase 2 L1 落地/回退记录
│   ├── PHASE3A_EMPIRICAL_REPORT.md # Phase 3A/3B 零 API 本机实证报告（冷启/检索/Codex 沙箱）
│   ├── VALIDATION_PLAN.md          # 三分法实施计划（直接采纳 / 本机检查 / 最小实验）
│   ├── windows-global/          # 主线一：Windows 全局优化（L1/L2/L3）
│   ├── wsl2-foundation/         # Stage B：WSL2 公共基础环境优化与跨 OS 实证对照
│   ├── harnesses/               # 主线二：六款 Harness 专项优化（L1/L2/L3）
│   └── decisions/               # 架构决策记录（ADR-001 ~ ADR-005）
└── handoffs/
    ├── CODEX_REVIEW_HANDOFF.md  # Codex 独立审查交接单
    └── reviews/                 # 外部/独立审查意见归档目录
```

---

## 新会话 / 新 Agent 快速恢复上下文

任何新接入的 AI Agent 或团队成员**无需依赖历史聊天记录**，只需按以下顺序读取 4 份轻量文档（总计约 2–3 分钟）：

1. [`AGENTS.md`](AGENTS.md) — 协作红线、阶段边界与证据纪律
2. [`STATUS.md`](STATUS.md) — 当前已完成项、待办项与下一步入口
3. [`ROADMAP.md`](ROADMAP.md) & [`docs/VALIDATION_PLAN.md`](docs/VALIDATION_PLAN.md) — 阶段目标与三类行动边界
4. 按当前任务直达 [`research/INDEX.md`](research/INDEX.md)、[`research/EVIDENCE_LEDGER.md`](research/EVIDENCE_LEDGER.md)、[`handoffs/CODEX_REVIEW_HANDOFF.md`](handoffs/CODEX_REVIEW_HANDOFF.md) 或目标 Harness 文档
