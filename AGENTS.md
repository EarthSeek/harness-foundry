# AGENTS.md — 项目工作规范（严格保持 <100 行）

## 0. 事实优先与安全红线（最高优先级）

- **实证优先于文档**：若仓库文档、历史报告与本机实测输出、官方最新版发布说明或源码事实冲突，一律以**真实命令输出、实际版本号与权威一手源**为准，不得盲从过时记录。
- **严禁越界操作**：未经用户明确授权，**禁止**修改宿主机持久配置（环境变量、注册表、系统 PATH、`.wslconfig`、各 Agent 全局配置）、安装/卸载软件、降级或重装 PowerShell、创建远程仓库或推送 GitHub。
- **诚实与可验证收尾**：严禁编造实测数据、隐瞒命令报错或跳过检查宣称完成；本机未实测的结论必须显式标注为`研究基线 / 待本机核查`，不得伪装成已验证结论。
- **不降级核心底线**：任何优化建议不得以降低模型等级/思考强度、牺牲任务质量或关闭 OS 沙箱/防病毒保护为代价。

## 1. 冷启动上下文恢复协议

新会话或新接入 Agent 不依赖聊天记录，按以下固定顺序恢复完整上下文：
1. 通读本文件（`AGENTS.md`）确认约束与规范；
2. 读取 `STATUS.md` 获取当前阶段、已完成交付物、阻塞项与下一优先动作；
3. 按需读取 `ROADMAP.md`、`docs/VALIDATION_PLAN.md`、`research/INDEX.md`、`research/EVIDENCE_LEDGER.md`；
4. 若执行独立审查，直读 `handoffs/CODEX_REVIEW_HANDOFF.md`；若涉 PS 版本议题，必读 `research/topics/powershell-7.6-vs-7.7.md`。

## 2. 研究资产与证据纪律

- **不可变原档**：`research/raw/` 下的原始研究文件与引用严禁修改或删除；阅读 R1–R3 正文时按 `research/raw/MANIFEST.md` 的行号跳过文末 Base64 图片行；阅读 R4 请读 `research/derived/R4_reuse-and-powershell-7.6-7.7-verification.md`。
- **证据分级强制标注**：新增或修正任何推荐项，须同步更新 `research/EVIDENCE_LEDGER.md` 并标注证据等级（**A** 官方文档/源码/发布，**B** 控制变量/大样本公开实测，**C** 可复现单机/单 Issue 工程报告，**D** 社区经验/待核验）及**适用版本窗口**。
- **不预设未决结论**：PowerShell 7.6 LTS vs 7.7 STS 与安装形态（MSI/MSIX/ZIP）兼容性在完成隔离变量验证前保持中立，严禁混测版本号与封装形态。
- **克制性能口径**：单机局部极值（如特定仓库千倍检索加速）不写成跨机器团队承诺；账单评估必须按真实计费口径（input / cache_write / cache_read / output），严禁只看原始输出 Token 削减率。

## 3. 不重复造轮子与轻量架构约束

- 提出任何工具、脚本或实验前，先查 `research/UPSTREAM_REUSE.md`；优先复用官方原生能力与上游开源设计（如 `agent-shell-context-bench`、Microsoft PowerShell 启动排查指南）。
- 仓库定位为轻量化 **Compatibility & Practices Layer**，拒绝过度工程化（不引入重型监控栈、非必要脚手架或多余构建依赖）。
- 多端规范文件约定：本项目仅维护根 `AGENTS.md` 与极简 `CLAUDE.md`（`@AGENTS.md`）；**勿新增重复的 `GEMINI.md` 或 `CODEBUDDY.md`**（防 Antigravity 双重加载与 WorkBuddy 跳过 `AGENTS.md`）。

## 4. 变更与交接规范

- 重大定位、分级或实验方法变更，必须在 `docs/decisions/` 新增或更新 ADR；
- 每次实质性任务收尾前，必须更新 `STATUS.md`（记录已完成项、未决项与变更文件），并校验所改文档间的交叉链接、版本口径与证据等级一致；
- 独立审查意见统一落盘于 `handoffs/reviews/YYYY-MM-DD_<agent>-<topic>.md`，不直接覆盖被审原稿。
