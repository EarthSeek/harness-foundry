# Codex 独立审查交接单（Independent Review Handoff）

- **交接对象**：OpenAI Codex（独立审查会话，不依赖初始化会话历史）
- **被审对象**：`d:\windows-agent-optimization`（Phase 0 项目初始化完整交付物）
- **交接发起方**：Antigravity（Phase 0 Project Lead）
- **交接日期**：2026-12-07
- **审查目标**：以独立、批判、实证视角审计本次初始化成果，发现事实误差、过度断言、证据断层、逻辑冲突或过度工程化隐患，确保进入 Phase 1（本机只读体检）前基线牢靠。

---

## 1. 严格安全与操作边界（请 Codex 审查全程遵守）

1. **仅审阅本仓库文件并输出审查报告**：**禁止**修改宿主机任何持久配置、安装/卸载软件、降级或重装 PowerShell、初始化/推送远程 GitHub 仓库。
2. **禁止直接修改原稿**：审查发现的问题统一写入独立审查报告文件（路径见 §4），不直接覆盖 `research/raw/` 任何原始档案，原则上也不在审查轮直接大改业务文档（除非用户显式要求 Codex 顺手修复）。
3. **不编造、不外推**：审查中如需核查原始报告表述，直接按 [`research/raw/MANIFEST.md`](../research/raw/MANIFEST.md) 给出的行号范围读原件（跳过文末 Base64 行），或读 [`research/derived/R4_reuse-and-powershell-7.6-7.7-verification.md`](../research/derived/R4_reuse-and-powershell-7.6-7.7-verification.md)。

---

## 2. Codex 快速恢复上下文阅读顺序（推荐 ≤5 分钟）

1. [`AGENTS.md`](../AGENTS.md) — 项目红线与协作规范
2. [`STATUS.md`](../STATUS.md) — 当前进度、已完成项与待决事项
3. [`README.md`](../README.md) & [`ROADMAP.md`](../ROADMAP.md) — 定位、双主线架构与分阶段计划
4. [`research/INDEX.md`](../research/INDEX.md)、[`research/EVIDENCE_LEDGER.md`](../research/EVIDENCE_LEDGER.md)、[`research/UPSTREAM_REUSE.md`](../research/UPSTREAM_REUSE.md)
5. [`research/topics/powershell-7.6-vs-7.7.md`](../research/topics/powershell-7.6-vs-7.7.md) 与 [`docs/decisions/`](../docs/decisions/README.md)
6. [`docs/VALIDATION_PLAN.md`](../docs/VALIDATION_PLAN.md)、[`docs/windows-global/README.md`](../docs/windows-global/README.md) 与 [`docs/harnesses/`](../docs/harnesses/README.md)

---

## 3. 重点审查清单（7 大独立审计维度）

请 Codex 逐项独立核查，对发现的任何问题明确给出文件路径、证据依据与改进建议：

1. **原始研究资产与引用完整性**：
   - 检查 `research/raw/` 下 4 份原件是否与 `MANIFEST.md` 一致、命名是否合理；
   - 抽检 `research/derived/R4_reuse-and-powershell-7.6-7.7-verification.md` 是否忠实还原了原始 JSON 正文与全部 20 条引用来源，有无遗漏或错位。
2. **跨报告冲突裁定的公允性（重点抽查 C-01 ~ C-08）**：
   - 检查 `research/INDEX.md` 总结的 8 处冲突是否存在遗漏的新冲突或裁定偏颇；
   - 特别审查证据台账（`EVIDENCE_LEDGER.md`）中各条目的 A/B/C/D 证据等级标注是否偏高或偏低（例如将社区单机复现误标为 A 级）。
3. **PowerShell 7.6 LTS vs 7.7 STS 议题中立性**：
   - 检查 `research/topics/powershell-7.6-vs-7.7.md`、`ADR-003`、`docs/windows-global/README.md` 与 `docs/harnesses/codex.md`/`deepseek-harness.md` 是否做到**真正不预设结论**；
   - 检查是否仍有残留的“必须卸载 MSIX / 必须降级 7.6”硬性措辞。
4. **“直接采纳 vs 本机只读检查 vs 最小补充实验”三分法合理性**：
   - 审计 `docs/VALIDATION_PLAN.md` 的 Bucket A / B / C 归类：有无把尚缺证据的项误放入“直接采纳”，或把公开已有定论的项冗余放入“最小实验”？
   - 检查实验设计（EXP-01~05）是否真正做到变量隔离、账单口径准确、避免重复造轮子。
5. **六款 Harness 专项文档的准确性与边界诚实性**：
   - 特别结合 Codex 自身对 `OpenAI Codex` Windows 执行器、MXC 沙箱、配置键（`allow_login_shell`、`prefer_mxc`、`[permissions]`、`tool_output_token_limit`、`agents.max_concurrent_threads_per_session`）的了解，核查 `docs/harnesses/codex.md` 及其他 5 份专项文档是否存在过时配置键、过度承诺或漏标注的前提条件。
6. **轻量架构与防过度工程化评估**：
   - 审计当前目录结构与文档总量：是否存在冗余文档、重复维护点或不必要的复杂度？
   - 检查 `AGENTS.md`（应 `<100` 行）、`CLAUDE.md` 桥接与防多端冲突策略是否合理。
7. **跨会话上下文冷恢复实测**：
   - 站在“完全没有看过初始化聊天记录”的视角，评估仅凭当前仓库文件是否能无歧义地接手 Phase 1 本机只读体检与后续迭代，指出任何上下文断层。

---

## 4. 标准化审查产出格式与回流闭环

请将审查报告保存至：

```text
handoffs/reviews/YYYY-MM-DD_codex-review-init.md
```

建议按以下极简结构输出，便于直接分诊修订：

```markdown
# Codex 独立审查报告 — Phase 0 初始化

- 审查日期：YYYY-MM-DD
- 审查范围：d:\windows-agent-optimization（Phase 0）
- 总体结论：Pass / Pass with Revisions / Block

## 1. Blocker（必须修订后才能进入 Phase 1）
- [B-01] 文件路径 | 问题描述 | 原档/官方依据 | 建议改法

## 2. Challenge（对冲突裁定、证据等级或分级归属的质疑）
- [CH-01] ...

## 3. Suggestion（轻量优化与可维护性建议）
- [S-01] ...

## 4. Confirmed Strengths（已核实稳健、无需改动的部分）
- ...
```

### 审查后闭环流程
1. Codex 完成审查并落盘报告后，在 `STATUS.md` 登记审查报告路径（或由主负责人登记）；
2. 项目负责人（或用户指定的 Agent）逐条响应所有 `Blocker` / `Challenge` / `Suggestion` 并修订受影响文档；
3. 全部 `Blocker` 清零后，向用户汇报并申请启动 **Phase 1（本机纯只读基线体检）**。

---

## 5. 可直接复制给 Codex 的启动提示词

```text
请作为独立审查者审查 d:\windows-agent-optimization 的 Phase 0 初始化成果。
请先阅读 AGENTS.md、STATUS.md 与 handoffs/CODEX_REVIEW_HANDOFF.md，严格遵守只读边界（不修改电脑持久配置、不安装软件、不降级 PowerShell、不操作 GitHub 远程仓库、不改动 research/raw/ 原档），按交接单中的 7 大审查维度独立审计，并将审查报告写入 handoffs/reviews/YYYY-MM-DD_codex-review-init.md。
```
