# ADR-005：采用 Agent Skills 开放标准（`agentskills.io`）渐进沉淀跨 Harness 可复用技能

- **状态**：`Accepted`
- **日期**：2026-12-07
- **证据来源**：Linux Foundation AAIF [`agentskills.io`](https://agentskills.io) 规范（A 级）、Antigravity 内置 `agy-customizations` 规范文档（A 级）、本机 DSH `0.2.2-rc.1` 源码 `dsh-skill-filesystem/lib/index.js`（A 级）、OpenAI Codex / Claude Code / ZCode / WorkBuddy 官方 Skills 文档（A 级）、`vercel-labs/skills`（`npx skills`）生态及本机 Windows NTFS Junction 非管理员实测（C+）。

## 1. 背景与目标

本项目不仅面向团队成员产出人类可读的优化手册，还应将**经过实证验证的高效执行经验**逐步转化为**可被 AI Agent 直接发现、按需加载并复用的 Agent Skills**，避免各成员与多款 Harness 重复踩坑或反复拷贝长提示词。

## 2. 决策内容

1. **直接复用成熟开放标准，不自造 Skill 格式或包管理器**：
   - 采用 Linux Foundation AAIF **Agent Skills 开放规范（`agentskills.io`）**：目录 `<skill-name>/SKILL.md`（YAML frontmatter 仅放必填 `name`/`description` 与必要 `compatibility`/`metadata`，正文遵循渐进披露 `<500` 行，按需附 `scripts/`、`references/`）。
   - 分发与安装优先复用成熟上游工具 **`npx skills`（`vercel-labs/skills` / `skills.sh`）**。
2. **单一事实源（DRY）：仓库规范根目录定为 `.agents/skills/`**：
   - 经一手核实，**OpenAI Codex**、**Google Antigravity** 与 **DeepSeek Harness（DSH）** 均原生自动发现工作区 `.agents/skills/*/SKILL.md`（DSH `dsh-skill-filesystem/lib/index.js` `L170/187` 实证支持项目 `.agents/skills` 与用户 `~/.agents/skills`）。
   - 面向使用专属目录的 Harness（Claude Code `.claude/skills`、ZCode `.zcode/skills`、WorkBuddy `.codebuddy/skills` / `.workbuddy/skills`、Antigravity 全局 `~/.gemini/config/skills`、Codex 全局 `~/.codex/skills`），优先用 `npx skills` 或 **Windows 免管理员权限的 NTFS Junction（`New-Item -ItemType Junction`）** 指向同一份源目录，**严禁在仓库内跨 6 端复制维护相似副本**。
   - 仅当某 Harness 存在经实证的差异时，在同一 Skill 内的条件段落或 `references/` 中补充轻量适配说明，不另建冗余体系。
3. **渐进沉淀准入门槛（反过度设计）**：
   - 不预先设计复杂的 Skill 分类树或占位模板；
   - 仅将**已在本机或受控实验验证有效、且显著减少试错/重复调用/安全风险**的经验逐步提炼为独立 Skill，每个 Skill 必须包含可验证的验收标准或零副作用只读脚本。

## 3. 考虑过的替代方案

- **为六款 Harness 分别建 `.codex/skills`、`.claude/skills`、`.zcode/skills` 等多套目录** — 拒绝。会产生严重维护漂移与重复内容，违背 DRY 与轻量原则。
- **现在就一次性规划并批量编写十余个 Skill** — 拒绝。未经实证沉淀的 Skill 易过时并污染上下文（`EV-T05`/`EV-T10`），须随 Windows 全局 → WSL2 → 各 Harness 实证推进逐步积累迭代。

## 4. 影响与约束

- 项目新增轻量导航文档 [`docs/SKILLS.md`](../SKILLS.md) 维护跨 Harness 发现矩阵与渐进沉淀清单；
- 首个实证种子 Skill 为 [`.agents/skills/windows-agent-preflight/SKILL.md`](../../.agents/skills/windows-agent-preflight/SKILL.md)，沉淀自已闭环验证的 Windows 全局被动自检与 L1/L2 诊断经验。
