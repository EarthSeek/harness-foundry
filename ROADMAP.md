# 项目演进路线图（Roadmap）

本项目是 EarthSeek 团队长期维护、实证驱动的 Windows AI Agent 兼容与实践薄层。整体推进严格遵循**“先整理核验 → 先被动清点（零副作用）→ 按需授权主动探测 → 先低风险止血 → 仅对真正未知项做最小实验 → 再沉淀多机兼容矩阵”**的渐进节奏。

---

## 阶段总览

| 阶段 | 名称 | 核心目标 | 宿主机变更权限 | 当前状态 |
|---|---|---|---|---|
| **Phase 0** | 项目初始化、研究归档与治理建基 | 归档 R1–R4 原档、建索引与证据台账、确立双主线×L1/L2/L3 架构、建 ADR 与 Codex 审查交接机制 | **严格禁止**（仅本仓库内写文档） | **已完成** |
| **Phase 0.5** | Codex 独立审查与基线修订 | 由独立 Codex 会话审计仓库一致性、证据边界与 PS 7.6/7.7 中立性，闭环修订全部 Blocker 与审查意见 | **严格禁止**（仅修订仓库与纯内存脱敏自测） | **已完成（已解阻）** |
| **Phase 1** | 本机纯被动只读基线清点（Bucket B1） | 零写入、零 Profile 执行、零会话/服务启动，按字段白名单采集 OS Build、`pwsh` 候选路径与元数据、PATH、工具链、CC Switch 与六款 Harness 静态快照 | **纯被动只读（零副作用、零凭证输出）** | **已完成（[`docs/BASELINE_SNAPSHOT.md`](docs/BASELINE_SNAPSHOT.md)）** |
| **Phase 1.5** | 授权后的有状态低风险探测（Bucket B2，按需） | 仅针对被动清点无法覆盖的项执行受控核查（本机完成 DSH `0.2.2-rc.1` `--dump-config`；遵令未启动 Claude Code） | **受控有状态探测（不改持久配置）** | **已完成（DSH 核查完成）** |
| **Phase 2** | Windows 全局与六款 Harness L1 必做落地 | 在用户逐项确认并记录原值备份后，落地已由 Phase 1 确认缺失/命中的高确定性 L1 止血项，记录前后验证与回退方式 | **受控可逆修改（需用户批准）** | **已完成（[`docs/PHASE2_ROLLOUT_LOG.md`](docs/PHASE2_ROLLOUT_LOG.md)）** |
| **Phase 3** | 最小化补充实验与 PS 7.6/7.7 专项验证（Bucket C） | **Phase 3A/3B（零 API 成本实证 + `7.6.10 LTS MSI` 闭环复测）已完成**（[`docs/PHASE3A_EMPIRICAL_REPORT.md`](docs/PHASE3A_EMPIRICAL_REPORT.md)）；Phase 3C（EXP-01C 双 ZIP 纯运行时对比、需 API 的 EXP-02/04/05）按需授权触发 | **按实验隔离协议执行** | **Phase 3A/3B 已完成 / 3C 按需待定** |
| **Phase 4** | L2/L3 进阶方案与团队多机兼容性矩阵 | 已沉淀团队首版 [`TEAM_UPGRADE_GUIDE.md`](docs/TEAM_UPGRADE_GUIDE.md) 与 [`AGENT_COLLABORATION_SYSTEM.md`](docs/AGENT_COLLABORATION_SYSTEM.md)；后续持续汇总 EarthSeek 多成员 Windows 环境实测与回归历史 | **按场景自选** | **首版团队文档已就绪 / 多机矩阵待扩展** |
| **Phase 5** | 独立 GitHub 仓库发布与持续维护 | 已完成全仓脱敏复核与本地 `git init` 首个基线提交（零远程、零推送）；后续经用户批准后再创建 EarthSeek 远端 GitHub 仓库并建立定期漂移复核节奏 | **本地 Git 已建基线；远端推送待批准** | **本地基线就绪 / 远端发布待批准** |

---

## 各阶段核心交付与退出标准（Exit Criteria）

### Phase 0 & 0.5：项目初始化与 Codex 独立审查闭环
- **交付物**：不可变原始档案与 SHA-256 清单（`research/raw/`）、R4 无损可读版、研究总索引、A/B/C/D 证据台账、上游复用清单、PS 7.6/7.7 开放研究文档、双主线 L1/L2/L3 初始基线、`AGENTS.md`/`CLAUDE.md`/`ROADMAP.md`/`STATUS.md`、4 份 ADR、Codex 审查交接单、Codex 独立审查报告及全部闭环修订。
- **退出标准**：全部原档字节一致、所有交叉链接有效、全部 Blocker（B-01/B-02）经修订与验收关闭、无越界系统修改。

### Phase 1：本机纯被动只读基线清点（Bucket B1）
- **交付物**：
  - 本地临时原始记录（仅放 `.gitignore` 忽略的 `local-snapshots/`，严禁提交）；
  - 可入库脱敏基线摘要（每条统一四列：`入口 | 版本来源 | 结果 | 证据范围`，所有路径占位符化、敏感字段按白名单过滤），并回填至 `docs/harnesses/*.md`。
- **退出标准**：六款 Harness、OS Build、`pwsh` 候选路径与静态配置白名单均已有明确记录（允许合法终态：`installed` / `not_installed` / `unreadable` / `not_tested` / `unknown`），且全过程未启动新服务、未发起模型请求、未加载用户 Profile、未泄露凭证、未写宿主机持久配置。

### Phase 1.5（按需）：有状态低风险探测（Bucket B2）
- **交付物**：按需记录的 Profile 计时、Codex MXC 分句自检、隔离目录 DSH 探测与会话 `/context` 快照。
- **退出标准**：明确本机真实命中的症状清单，为 Phase 2 条件化落地提供一手依据。

### Phase 2：L1 必做项落地与验证
- **交付物**：逐项可逆落地报告（含修改前原值与作用域记录、生效验证输出、按原值回退说明），同步更新 `EVIDENCE_LEDGER.md` 中的本机核查状态。
- **退出标准**：无功能回退、无模型/思考强度降级、无安全边界削弱。

### Phase 3：最小化补充实验（详见 [`docs/VALIDATION_PLAN.md`](docs/VALIDATION_PLAN.md)）
- **交付物**：仅覆盖按需触发的 1–5 项最小对照记录（交替 A/B 顺序、按供应商准确计费口径、质量一票否决、允许结论为`证据不足`），并更新 [`ADR-003`](docs/decisions/ADR-003-powershell-7.6-vs-7.7-open-investigation.md) 中 PowerShell 7.6 LTS vs 7.7 STS 议题状态。
- **退出标准**：每项实验产出明确的“固化采纳 / 保持默认 / 条件适用 / 证据不足”裁定并同步更新证据台账与对应专项文档。

### Phase 4 & Phase 5：团队化与长期维护
- 建立多成员兼容性矩阵（记录环境维度、Harness 版本、PS 版本/安装形态、通过/失败记录）；
- 维护轻量“已修复 / 已失效（Superseded / Resolved）”归档区，防止过时规避方案继续污染配置；
- 在确认需要更大规模跨 OS/Shell 基准时，优先向上游 [`LittleMeHere/agent-shell-context-bench`](https://github.com/LittleMeHere/agent-shell-context-bench) 贡献 adapter 或基于其做薄扩展，绝不重造基准平台。
