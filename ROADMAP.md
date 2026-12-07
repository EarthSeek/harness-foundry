# 项目演进路线图（Roadmap）

本项目是 EarthSeek 团队长期维护、实证驱动的 Windows AI Agent 兼容与实践薄层，最终既产出面向成员的升级与协作手册，也将经实证验证的高效执行经验**渐进沉淀为跨 Harness 可复用的 Agent Skills**（遵循 `agentskills.io` 开放标准，见 [`ADR-005`](docs/decisions/ADR-005-cross-harness-agent-skills-standard.md) 与 [`docs/SKILLS.md`](docs/SKILLS.md)）。

## 长期推进主线（四段递进 + 渐进沉淀 Skills）

1. **Stage A — Windows 全局执行环境优化**：完成跨 Harness 公共底座（PowerShell 7.6.10 LTS MSI、UTF-8、`rg`/`fd`/`.ripgreprc`、Git 缓存与长路径/中文路径、同卷 `uv` 缓存、CC Switch 排雷、极简跨端守则）与零 API 实证；沉淀首个自检 Skill。
2. **Stage B — WSL2 公共基础环境完善**：对本机 WSL2 发行版、`.wslconfig`、ext4 工作区、POSIX 工具链（`rg`/`fd`/`uv`/`git`/`bwrap`/`socat`）、`inotify` 上限与 Windows PATH 互操作开销做实证体检与可逆优化，建立与 Windows 原生环境的同题对照数据。
3. **Stage C — 六款 Harness 针对性专项优化**：在稳固的 Windows + WSL2 公共底座上，逐端深化 Codex、Antigravity、Claude Code、DSH、ZCode、WorkBuddy 的原生能力（沙箱、LSP、Worktree、PTC/Code Mode、MCP 延迟加载与防冲突配置），按需沉淀轻量适配说明或专项 Skill。
4. **Stage D — Windows 与 Linux 执行环境优势互补探索 & 团队化复用**：基于实测收益清晰划定“Windows 原生高效率场景 vs WSL2/Linux ext4 高效率场景”的任务路由与无缝衔接模式，汇总 EarthSeek 多机兼容矩阵，持续迭代可复用 Agent Skills（绝不预造复杂体系，始终以实际收益与可靠证据为唯一准入标准）。

---

## 阶段总览

| 阶段 | 名称 | 核心目标 | 宿主机变更权限 | 当前状态 |
|---|---|---|---|---|
| **Phase 0** | 项目初始化、研究归档与治理建基 | 归档 R1–R4 原档、建索引与证据台账、确立双主线×L1/L2/L3 架构、建 ADR 与 Codex 审查交接机制 | **严格禁止**（仅本仓库内写文档） | **已完成** |
| **Phase 0.5** | Codex 独立审查与基线修订 | 由独立 Codex 会话审计仓库一致性、证据边界与 PS 7.6/7.7 中立性，闭环修订全部 Blocker 与审查意见 | **严格禁止**（仅修订仓库与纯内存脱敏自测） | **已完成（已解阻）** |
| **Phase 1 / 1.5** | 本机纯被动只读基线清点（B1）+ DSH 轻量探测（B2） | 零副作用基线快照 + DSH `0.2.2-rc.1` 配置树核查（严格禁启 Claude Code） | **只读 / 受控低风险探测** | **已完成（[`BASELINE_SNAPSHOT.md`](docs/BASELINE_SNAPSHOT.md)）** |
| **Phase 2 / 3A / 3B** | **Stage A：Windows 全局优化闭环 + 零 API 实证 + 首个 Skill 沉淀** | 落地 P2-01～P2-14（含 `PS 7.6.10 LTS MSI`、Git `longpaths`/`quotepath`、同卷 `UV_CACHE_DIR`），完成 Codex `elevated` 沙箱 5/5 闭环实证，确立 `ADR-005` 并沉淀 [`.agents/skills/windows-agent-preflight`](.agents/skills/windows-agent-preflight/SKILL.md) | **受控可逆修改（已全部验证）** | **已完成（[`PHASE2_ROLLOUT_LOG.md`](docs/PHASE2_ROLLOUT_LOG.md)、[`PHASE3A_EMPIRICAL_REPORT.md`](docs/PHASE3A_EMPIRICAL_REPORT.md)）** |
| **Phase 4** | **Stage B：WSL2 公共基础环境体检、优化与双轨实证对照** | 已体检 3 套发行版与 `.wslconfig`，为 `Ubuntu-24.04` 与 `Ubuntu` 26.04 补齐 `rg`/`fd`/`jq`/`sqlite3`/`socat`/`uv 0.13.13`/`.ripgreprc`/Git/`inotify=512`，关闭 `Ubuntu` 26.04 `appendWindowsPath`（`37.2×` 提速），实测 Windows NTFS vs WSL2 `ext4` vs `/mnt/d` 9P，并沉淀 [`wsl2-agent-preflight`](.agents/skills/wsl2-agent-preflight/SKILL.md) | **受控可逆修改（已验证，含精确回退）** | **已完成（[`docs/wsl2-foundation/README.md`](docs/wsl2-foundation/README.md)）** |
| **Phase 5** | **Stage C：六款 Harness 针对性深度优化与专项适配** | 完成全部六端实机配置深度审计与针对性加固（DSH `DSH_PERMISSION_MODE=workspace-write` & `resolvePwshPath()` 实证、Antigravity `hooks.md` 边界核实、ZCode `4.1.2` / WorkBuddy `5.12.3` 实机目录与安全策略核验、Codex 闭环、Claude 零启纯静态就绪，以及 6 端 + 双 WSL2 零复制 Skills 联接验证） | **受控可逆修改（已验证，零 Claude 启动）** | **已完成（[`docs/harnesses/README.md`](docs/harnesses/README.md)）** |
| **Phase 6** | **Stage D：Windows / Linux 优势互补、团队多机矩阵与 Skills 持续迭代** | 在实战中验证双轨互补路由、按需授权开展付费 API 对照（EXP-02/04/05）、扩展 EarthSeek 团队多机兼容矩阵、经用户批准后建仓推送 GitHub 并渐进迭代 `.agents/skills/` | **本地 Git 持续演进；远端推送待批准** | **当前阶段（长期演进）** |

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
