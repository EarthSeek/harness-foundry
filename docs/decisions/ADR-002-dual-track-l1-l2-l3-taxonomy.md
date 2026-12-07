# ADR-002：采用“Windows 全局 + 六款 Harness”双主线与 L1/L2/L3 分级体系整合既有研究

- **状态**：`Accepted`
- **日期**：2026-12-07
- **证据来源**：R1–R4 全文交叉分析（[`research/INDEX.md`](../../research/INDEX.md) 冲突 **C-03**、**C-05**、**C-06**）

## 1. 背景与问题

现有四份研究报告之间存在明显的路线张力：
- **R1 与 R2** 侧重“算存同域 + 视图桥接”的 WSL2 重度迁移、ReFS Dev Drive、cgroups v2 并发调度与本地 OTel Collector 工程治理；
- **R3** 主动收束回“保留现有 Windows 客户端、零插件、低风险、极简可逆”的桌面实战方案；
- **R4** 进一步强调只抓证据充分的高杠杆项（`pwsh` 路径/形态、`rg`/`fd`、非交互 Profile 隔离与已知 Harness 回归）。

若简单抛弃 R1/R2，会丢失多 Agent 并发、大仓库 WSL2 科研计算与 OTel/ETW 深度排障等高价值资产；若强行要求全员按 R1/R2 改造系统，又会违反轻量、低风险和保留 Windows 桌面体验的初衷。

## 2. 决策内容

采用**两条正交主线 × 三级渐进分层（+ P3 反模式排雷）**统一整合全部研究资产：
- **主线一（`docs/windows-global/`）**：跨六款 Harness 共享的 Windows 执行层基建、只读自检、极简全局守则与并发/观测架构。
- **主线二（`docs/harnesses/`）**：Codex、Antigravity、Claude Code、DSH、ZCode、WorkBuddy 各自独立建档，按统一模板维护。
- **三级分层定义**：
  - **L1 必做（Baseline）**：证据充分、零破坏、完全可逆、保留 Windows 原生体验的确定性止损与防试错项；
  - **L2 可选（Scenario-driven）**：视具体场景、仓库规模或最小验证结果按需启用（如原生 LSP、PTC/Code Mode、ReFS Dev Drive、输出截断定标）；
  - **L3 进阶（Power-user & Engineering）**：面向重度 Linux/科研任务、多 Agent 并发与持续排障（WSL2 ext4 双轨、Worktree + 共享缓存、`.wslconfig` 纠偏、OTel/ETW、Fail-Closed Hooks）；
  - **P3 排雷（Explicitly Excluded）**：已被实证证伪或破坏安全的做法，明确列出禁止采用。

## 3. 考虑过的替代方案

- **仅保留 R3 的单层扁平清单** — 拒绝。无法覆盖团队内使用 WSL2 科研计算与多 Agent 并行工作流的高阶成员需求。
- **按原报告时间线（一期/二期/三期）直接对外展示** — 拒绝。存在大量重复论述与 8 处前后冲突，读者与后续 Agent 极易踩坑。

## 4. 影响与约束

- 原始四份报告保留在 `research/raw/` 作为不可变审计溯源；日常操作与后续迭代一律以 `docs/` 双主线文档与 `research/EVIDENCE_LEDGER.md` 为单一事实源（Single Source of Truth）。
- 新成员只需执行 L1 即可获得绝大部分止损收益，不会被 L3 的 WSL2/OTel 复杂度吓退。
