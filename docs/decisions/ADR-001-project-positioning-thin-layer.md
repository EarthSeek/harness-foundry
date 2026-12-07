# ADR-001：项目定位为“Windows AI Agent 兼容与实践薄层”，不自建优化框架或 Benchmark 平台

- **状态**：`Accepted`
- **日期**：2026-12-07
- **证据来源**：R3 §7.4、R4 §已有项目复用 & §最小自建范围、[`research/UPSTREAM_REUSE.md`](../../research/UPSTREAM_REUSE.md)

## 1. 背景与问题

项目启动前已完成四份深度研究报告。早期阶段（R1/R2）倾向构建完整的系统调优方案与监控采集链路，但在 R4 检索上游开源生态后发现：
- 通用跨 OS/Shell 基准框架已有 MIT 开源的 `LittleMeHere/agent-shell-context-bench`（已含 Claude Code / Codex / Antigravity adapter 与预注册方法学）；
- PowerShell 启动排查已有微软官方 `startup-performance.md` 权威方法论；
- 通用 Windows 系统级 tweak 工具（如 `AlexDo96/agentic-workstation-optimizer`）覆盖面过宽（电源/网卡/GPU/注册表），与本项目“聚焦降低 Agent 执行失败与无效 Token”的目标不匹配；
- 但同时**不存在**任何一个现成仓库同时覆盖 Codex、Antigravity、Claude Code、DSH、ZCode、WorkBuddy 六款 Harness 的 Windows 兼容性矩阵与 L1/L2/L3 可执行团队实践。

## 2. 决策内容

将本仓库明确定位为 **EarthSeek 团队的 “Windows AI Agent Compatibility & Practices Layer（兼容与实践薄层）”**：
1. **团队自建仅限薄层**：维护 L1/L2/L3 实践指南、六款 Harness 版本兼容性矩阵、极少量只读检查规范、真实遇到的回归记录与最小验证结果。
2. **上游优先复用**：通用基准方法学与 adapter 引用/按需贡献给 `agent-shell-context-bench`；PowerShell 诊断遵循微软官方文档；搜索/包管理/沙箱/编排/观测优先复用成熟 CLI（`rg`/`fd`/`uv`）与各 Harness 官方原生能力。
3. **保持架构轻量**：仓库主体为结构化 Markdown 知识资产与不可变研究原档，拒绝过度工程化与多余依赖。

## 3. 考虑过的替代方案

- **替代方案 A：自研跨六款 Harness 的“一键 Windows Agent 自动优化脚本与 Benchmark 平台”** — 拒绝。维护成本极高，易与各 Harness 快速迭代漂移，且容易重造已有轮子或引入大面积宿主机变更风险。
- **替代方案 B：直接 fork `agentic-workstation-optimizer` 或 `agent-shell-context-bench` 作为主仓** — 拒绝。前者包含大量超出目标的高风险 OS tweak；后者尚处 `pre-registered` 且缺 3 款国产/特定 Harness，适合作为上游基准引用而非团队实践主仓。

## 4. 影响与约束

- 任何新增工具或实验提案必须先通过 `research/UPSTREAM_REUSE.md` 核查是否可复用上游。
- 本仓库长期易维护、对任意新接入 AI Agent 均低上下文负担、易于开源共享。
