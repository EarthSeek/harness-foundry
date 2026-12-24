# 架构决策记录（Architecture Decision Records）

本目录记录影响项目定位、分级体系、证据方法论与关键技术路线的长期决策，确保后续不同 Agent 或新会话理解“为什么这样设计”，避免反复推翻共识或重踩旧坑。

## 决策索引

| ADR 编号 | 标题 | 状态 | 日期 |
|---|---|---|---|
| [ADR-001](./ADR-001-project-positioning-thin-layer.md) | 项目定位为“Windows AI Agent 兼容与实践薄层”，不自建优化框架或 Benchmark 平台 | `Accepted` | 2026-12-07 |
| [ADR-002](./ADR-002-dual-track-l1-l2-l3-taxonomy.md) | 采用“Windows 全局 + 六款 Harness”双主线与 L1/L2/L3 分级体系整合既有研究 | `Accepted` | 2026-12-07 |
| [ADR-003](./ADR-003-powershell-7.6-vs-7.7-open-investigation.md) | 将 PowerShell 7.6 LTS 与 7.7 STS 版本及安装形态兼容性列为开放待研究事项，不预设结论 | `Accepted (7.6.10 MSI Verified; Engine Open)` | 2026-12-07 |
| [ADR-004](./ADR-004-evidence-grading-and-anti-patterns.md) | 统一 A/B/C/D 四级证据标准、真实计费账单口径与 P3 反模式排雷红线 | `Accepted` | 2026-12-07 |
| [ADR-005](./ADR-005-cross-harness-agent-skills-standard.md) | 采用 Agent Skills 开放标准（`agentskills.io`）渐进沉淀跨 Harness 可复用技能 | `Accepted` | 2026-12-07 |
| [ADR-006](./ADR-006-empirical-benchmark-analytics-repository.md) | 建立数据驱动、零 PII 门禁的可复现基准仓库架构 | `Superseded by ADR-007` | 2026-12-08 |
| [ADR-007](./ADR-007-agent-first-step-embedded-comparisons.md) | 转向高 Star Agent-First 仓库结构、步骤内嵌对比可视化与真机控制变量 A/B Token 实证 | `Partially Superseded by ADR-011` | 2026-12-08 |
| [ADR-008](./ADR-008-declarative-reconciler-and-wsl-architecture.md) | 声明式期望状态收敛器、断继承 ACL 安全边界与零唤醒自愈哨兵架构 | `Partially Superseded by ADR-011` | 2026-12-20 |
| [ADR-009](./ADR-009-three-stage-diagnose-plan-sandbox-verify.md) | 统一三阶段产品形态（Diagnose → Plan / Dry-Run → Sandbox Verify）与通用家庭版 Hyper-V 生成器 | `Partially Superseded by ADR-011, ADR-012` | 2026-12-21 |
| [ADR-010](./ADR-010-exp02-codex-tool-output-token-limit.md) | EXP-02 Codex `tool_output_token_limit` 判定规则与本机结论（全部历史上限 `14.66%` 达门槛，但 `2026-12-07` 之后仅 `3.97%` / 约 `$9/月`，不启动第二步并保持默认；主力模型更换或长日志增多时重跑） | `Accepted` | 2026-12-22 |
| [ADR-011](./ADR-011-batch-b1-repository-pruning-and-extras-split.md) | 批次 B1 仓库删减：Hyper-V Home 与 Sentinel/Prewarmer 迁入 `extras/`、删除文本后端与多余 SVG/可视化引擎、明晰 `C:\Tools\bin` 按需定位、修复 `reconcile_user_drifts` 逐文件 SHA-256 回滚 | `Accepted` | 2026-12-23 |
| [ADR-012](./ADR-012-cli-check-fix-undo-and-slim-readme.md) | 批次 B2：主入口精简为 `check / fix / undo`（保留 `diagnose / plan / verify` 别名）、共享回滚与三项边界修复、首页 README（`<=6 KB`）与 `llms.txt`（`<=3.5 KB`）瘦身并外置中英文详细指南 | `Accepted` | 2026-12-23 |

## 新增 ADR 极简模板

新增决策时按 `ADR-NNN-short-slug.md` 命名，包含四节即可：
1. **背景与问题（Context）**
2. **决策内容（Decision）**
3. **考虑过的替代方案（Alternatives Considered）**
4. **影响与约束（Consequences）**
