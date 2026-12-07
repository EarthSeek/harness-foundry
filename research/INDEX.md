# 研究资产总索引（Research Index）

本索引汇总项目初始化阶段整理的全部四份深度研究报告（R1–R4），理清其演进谱系、重叠部分、跨报告冲突裁定与尚未覆盖的证据缺口。后续任何 Agent 或贡献者在新增调研、调整推荐项或开展实验前，应先查阅本索引与 [`EVIDENCE_LEDGER.md`](./EVIDENCE_LEDGER.md)。

> **时间与证据边界提示**：R1–R4 所引用的官方版本、Issue 状态、学术论文与生命周期数据均核查至 **2026 年 12 月上旬（截至 2026-12-07）**。多个 R 报告反复转引同一上游实测时仍只计为**单一来源**；所有涉及六款快速迭代 Harness 的结论均受“观察版本窗口”约束，未经本机核查前一律属于`研究基线 / 待本机核查`。

---

## 1. 四份研究报告谱系与定位

| 编号 | 归档文件（只读原件） | 标题 | 核心定位与贡献 | 引用规模 |
|---|---|---|---|---|
| **R1** | [`raw/2026-12-07_R1_windows-agent-environment-dual-track-architecture.md`](./raw/2026-12-07_R1_windows-agent-environment-dual-track-architecture.md)（正文 `L1–L514`） | *Windows 多 AI Agent 高效执行架构与运行环境深度优化方案* | **一期全景方案**：核查 11 条初始研究线索、横向评估 9 类执行环境、提出“算存同域 + 视图桥接”双轨架构（Windows 本地轨 + WSL2 轨）、分析 Token 经济学与 P3 排雷、逐一展开六款 Agent 方案与九大工作场景路由、提出 4 项对照实验（E1–E4）。 | 137 条 URL + 4 图 |
| **R2** | [`raw/2026-12-07_R2_execution-layer-tooling-and-governance.md`](./raw/2026-12-07_R2_execution-layer-tooling-and-governance.md)（正文 `L1–L328`） | *Windows 多 AI Agent 执行层、工具链与工程治理深度优化方案（第二阶段增量研究）* | **二期增量与工程治理**：解剖进程/Shell 快照/ConPTY/9P 底层延迟；6 维工具链定量对比；PTC/Code Mode 实证分水岭；`AGENTS.md` 效率-成本悖论与 6 端发现机制陷阱；WSL2 共享 VM / cgroups v2 / 共享缓存治理；长任务断点与无人值守安全模型；CC Switch + OTel + ETW 观测；官方 Roadmap 研判；并对 R1 的 8 项性能宣称与 `.wslconfig` 做多源复核。 | 243 条 URL + 6 图 |
| **R3** | [`raw/2026-12-07_R3_windows-native-minimal-optimization.md`](./raw/2026-12-07_R3_windows-native-minimal-optimization.md)（正文 `L1–L418`） | *Windows 下六款 AI Agent 高效执行与防试错完整优化报告* | **三期 Windows 原生极简收束**：回归“保留 Windows 客户端、零插件、低风险、可回退”目标；提供 6 条只读自检、5 项零插件 Windows 基础配置（含 `.ripgreprc`）、12 行极简全局守则；补充多项实操细节（Codex `Git\bin` PATH 坑与 MSIX 1312 坑、Antigravity 324 会话审计与 `/compact <focus>`、DSH `0xC0000142` 两类宿主故障、ZCode `#466` 排障与 WorkBuddy CLI 高杠杆变量）与 3 项极简 A/B 测试。 | 136 条 URL + 3 图 + 2 公式图 |
| **R4** | 原件 [`raw/2026-12-07_R4_reuse-and-powershell-7.6-7.7-verification.raw.json`](./raw/2026-12-07_R4_reuse-and-powershell-7.6-7.7-verification.raw.json) / 可读版 [`derived/R4_reuse-and-powershell-7.6-7.7-verification.md`](./derived/R4_reuse-and-powershell-7.6-7.7-verification.md) | *Windows AI Agent 执行优化：已有成果复用与 PowerShell 7.6/7.7 专项核查* | **复用评估与 PS 7.6/7.7 专项纠偏**：确立仓库定位于**团队兼容与实践薄层**而非新框架/新 Benchmark 平台；核实 `LittleMeHere/agent-shell-context-bench` 与 `AlexDo96/agentic-workstation-optimizer`；查清 PowerShell **7.6.10 LTS**（`CVE-2026-121675`）与 **7.7.0 STS**（无 MSI 包）的官方事实，排除多个将 Harness/封装/PTY 缺陷误归因于 PowerShell 大版本的推论。 | 38 组正文引用 + 1 条来源脚注（20 条去重 URL；派生版正文 `[1][2]` 为编号查找标记）+ 74 条检索记录 |

---

## 2. 高重叠主题汇总（已识别重复，避免多处摘抄）

以下主题在 R1–R3 间存在大量重复论述，已去重收敛至 [`EVIDENCE_LEDGER.md`](./EVIDENCE_LEDGER.md) 及 `docs/` 对应主线文档：

1. **Prompt Cache 经济学与 P3 排雷**（R1 §3.1、R2 §2.1、R3 §7.3）：共同引用 HarnessTax、PointFive、JetBrains SkillsBench 与 Caveman，均否决外部有损 CLI 压缩代理与过早自动压缩。
2. **Claude Code Windows 已知延迟与修补**（R1 §4.2、R2 §1.1/§8.3、R3 §5.3）：`#101009`、`#81519`、`#80670` 在三份报告中重复出现（注意 `#81519` 实测来自 CLI `2.1.220`，在新版须先验症状）。
3. **跨 OS 9P/DrvFs 禁区与 Codex UNC 毒化**（R1 §1/§4.1、R2 §1.1/§1.3、R3 §1.2/§5.1）：`codex#26149`/`#26766`/`#35380` 与 `dsh#9651` 结论一致。
4. **基础 Windows 工具链与 CC Switch 体检**（R1 §3.2、R2 §6.1/§8.3、R3 §3）：`PYTHONUTF8=1`、`rg`/`fd`、Git 缓存三键、CC Switch `#9719`/`#6975`/`#8205`/`#3784`。
5. **PTC / Code Mode / REPL 分水岭与 AGENTS.md 发现陷阱**（R2 §2.3/§3、R3 §4/§6）。

---

## 3. 跨报告冲突与关键纠偏（9 项核心分歧）

| 冲突 ID | 冲突焦点 | 报告间分歧 | 当前项目裁定（含证据边界） | 关联文档 |
|---|---|---|---|---|
| **C-01** | `LittleMeHere/agent-shell-context-bench` 是否存在 | **R1**（L5、13）称未核实；**R4**（L15 及来源 11、19）已核实仓库存在（MIT，区分已注册 adapter、可运行单元与待实机 smoke 单元，正式数据未发布）。 | **采信 R4 存在性纠正**。列为上游方法学与 adapter 参考，暂不立即 fork，不可充当跨平台性能结论。 | [`UPSTREAM_REUSE.md`](./UPSTREAM_REUSE.md) |
| **C-02** | PowerShell 7.6 vs 7.7 及 MSI vs MSIX 归因 | **R3**（L180–182）硬性要求卸载 MSIX 并用 `--installer-type wix` 安装 MSI；**R4**（L35、77–83、116）指出 7.7.0 起无 MSI 包、Codex `#26803` 在 `0.148.0` 对 MSIX 与 MSI 绝对路径均成功（注：报告者未在 `0.146/0.147` 重测 MSI，强归因限该窗口，单机对照按 **C+**），且禁止混测版本与封装。 | **列为开放待研究事项，严格不预设结论**（ADR-003）。Phase 1 先被动清点候选路径与安装元数据。 | [`topics/powershell-7.6-vs-7.7.md`](./topics/powershell-7.6-vs-7.7.md)、[`ADR-003`](../docs/decisions/ADR-003-powershell-7.6-vs-7.7-open-investigation.md) |
| **C-03** | 整体路线：重度双轨 WSL2 + Dev Drive + OTel vs 极简 Windows 原生薄层 | **R1/R2** 偏重双轨迁移与工程治理；**R3** 收束回 Windows 原生极简；**R4** 收缩为团队兼容与实践薄层。 | **以双主线 × L1/L2/L3 分层整合**（ADR-001/002；其依据是项目范围与实施成本取舍，尚无团队全体实测收益）。 | [`ADR-001`](../docs/decisions/ADR-001-project-positioning-thin-layer.md)、[`ADR-002`](../docs/decisions/ADR-002-dual-track-l1-l2-l3-taxonomy.md) |
| **C-04** | DeepSeek Harness (DSH) Windows 执行路径 | **R1**（L294）建议直接迁 WSL2；**R3**（L268–275）改为先在控制台 `dsh web` 试跑并凭 `0xC0000142` 分流；**R4**（L45）指出该码跨 PS 5.1/7.6.6 复现、非 PS 版本故障。 | **先保留原生入口、再结合完整症状条件分流**：`0xC0000142` 仅为 DLL 初始化失败结果码，不同宿主故障可产生同一码，单次失败/成功不足以武断定性 GPO/CNG，须结合版本、宿主、预设、沙箱与已有日志综合判断（绝不以“降级 PS”或 `danger-full-access` 绕过）。 | [`docs/harnesses/deepseek-harness.md`](../docs/harnesses/deepseek-harness.md) |
| **C-05** | ZCode Windows 本地轨与远程轨及默认 Shell 选择 | **R1**（L340–344）已区分本地与 WSL 远程互补双轨；**R3**（L300、305、312）基于 Win10 + `3.10.2` 个案（`#466`）提出中英文用户名硬分流。 | **本地轨与 WSL 远程轨互补；收窄 `#466` 适用范围**：非 ASCII 用户名仅作排障线索，不作为 `v3.18.2+` 必然失败结论，仅在相符环境实际触发 Exit 127 时给出切 CMD 的可回退方案。 | [`docs/harnesses/zcode.md`](../docs/harnesses/zcode.md) |
| **C-06** | 全局指令文件长度与粒度（`<100 行` vs `12 行`） | **R2**（L93–101）给出 `<100 行` 仓库根契约；**R3**（L140–155）给出 12 行用户级守则模板。 | **按作用域分层互补**：仓库根 `<100 行` 是维护约束，用户级“12 行”是实用精简示例（并非经实验证明的跨工具最优字数），严禁两层重复堆叠。 | [`docs/windows-global/README.md`](../docs/windows-global/README.md) |
| **C-07** | `.wslconfig` 内存回收与 Swap 参数 | **R1**（L83–92）已用 `dropCache` 但未显式设 `swap`；**R2**（L143、275）针对特定紧内存与 systemd/Docker 场景提出“统一 `8–16GB swap`、禁 `gradual`/零 swap”。 | **收窄为条件化 L3 调优（不进 Bucket A 直接采纳）**：微软默认 swap 随宿主内存动态计算，且 `WSL#40420` 原报告亦含启用 swap 情形；保留版本、内存压力与 systemd/Docker 负载前提，不设一刀切固定值。 | [`docs/windows-global/README.md`](../docs/windows-global/README.md) |
| **C-08** | 单一来源性能倍率口径过宽 | **R1/R3** 多次引用 Dev Drive 30%、`uv` 10–100×、PyTorch 3×、Antigravity 324 会话 `fd`/`rg` 千倍极值；**R2 §8.1** 与 **R4** 收敛口径。 | **严禁单机极值外推为团队承诺**：Antigravity 324 会话样本评为 B-（单机单 Harness，跨六端“缺工具必然退化”的外推仍待验证；多份 R 报告转引同一实测仍计为单一来源）。 | [`ADR-004`](../docs/decisions/ADR-004-evidence-grading-and-anti-patterns.md) |
| **C-09** | 子代理降级为 Flash/Flash Lite 或临时调低思考强度（**新增**） | **R1/R2/R3** 在 Antigravity `/run-workflow`（分流 `flash`/`flash_lite`）及 ZCode（`Ctrl+T` 临切思考强度、子代理用 Flash）中把模型/思考降级列为提效建议；但与本项目核心底线（`AGENTS.md §0`：不降模型等级与思考强度）直接冲突。 | **严格执行项目核心红线，明确否决模型/思考降级建议**：保留任务拆分、最小只读工具集与并发上限控制，子任务默认沿用用户已选模型等级与思考强度。 | [`AGENTS.md`](../AGENTS.md)、[`antigravity.md`](../docs/harnesses/antigravity.md)、[`zcode.md`](../docs/harnesses/zcode.md) |

---

## 4. 已识别的研究遗漏与证据缺口（7 项待补全）

1. **零本机实测基线（最高优先缺口）**：R1–R4 全为外部文献/Issue/公开实测调研，尚未采集当前工作站的 OS Build、`pwsh` 候选路径与封装元数据、PATH/用户名/ExecutionPolicy、基础工具链及六款 Harness 实机版本（须按 `VALIDATION_PLAN.md` Bucket B1 纯被动脱敏采集）。
2. **PowerShell 7.6.10 LTS vs 7.7.0 STS × 安装形态 × 六款 Harness 实测空白**：截至 2026-12-07 公开资料无严格隔离变量的端到端对照数据。
3. **WorkBuddy 桌面端底层执行器黑盒**：官方文档截至 2026-12 仍未公开桌面端底层 Shell 切换项与原生 WSL 开关。
4. **上游开源 Benchmark 的 Harness 与 PS 版本缺口**：`agent-shell-context-bench` 未覆盖 DSH / ZCode / WorkBuddy，且 Windows PS 7 锁定在 7.6.2（低于安全补丁 7.6.10 且无 7.7）。
5. **非编程场景定量实证偏弱**：现有学术基准主要聚焦编码任务，科研数据处理与桌面办公场景实证仍少。
6. **多成员/多机环境差异未验证**：企业 GPO、中文用户名、杀软/代理、硬件与 Win11 Build 差异尚未沉淀团队多机兼容性矩阵。
7. **快速迭代导致的版本漂移追踪缺口**：六款 Harness 高频发布，所有历史缺陷均须在落地前结合本机版本号与症状复核。
