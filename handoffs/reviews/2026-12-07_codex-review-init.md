# Codex 独立审查报告 — Phase 0 初始化

- 审查日期：2026-12-07
- 审查范围：`D:\windows-agent-optimization` 的 Phase 0 交付物，按交接单七个维度审查。
- **总体结论：Block。** 原档完整，PowerShell 选型保持开放。当前 Phase 1 清单会让接手者运行可能产生写入的探测，并可能将带凭证的配置送入会话或基线记录。先修订 B-01、B-02，再按交接单申请启动 Phase 1。
- 证据边界：仓库文件、引用映射和文内相对文件链接已在本机复核。产品行为按标明的上游版本和来源判断。六款 Harness 在本机的版本、实际执行器、沙箱可用性和性能均为 **研究基线 / 待本机核查**。本轮未启动 Phase 1。

## 1. Blocker · 进入 Phase 1 前修订

### B-01　“零写入”清单会执行用户代码并启动有状态会话

`docs/VALIDATION_PLAN.md:34–53` 将加载 Profile 的冷启动计时、Codex 沙箱状态、DSH 会话内的 `Write-Output ok` 与静态清点并列。`docs/harnesses/deepseek-harness.md:21–29,69` 进一步要求启动 `dsh web` 并发起一轮工具调用。Profile 本身是可执行脚本。DSH 上游在 `0.2.2-alpha.3` 等版本观察到，启用工作区变更插件后，轮次开始时会写临时 Git 索引及树对象。即使测试命令只打印文本，外层会话仍可能产生状态。Codex 专项 L34 也预期存在沙箱日志。[PowerShell Profile 文档](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_profiles) · [DSH 工作区快照报告](https://github.com/deepseek-ai/deepseek-harness/discussions/13245)

**关闭条件**：在 Bucket B 和相应专项入口保留读取现有安装元数据、配置白名单和既有状态记录。Profile 只查存在性，需要时静态检查相关加载项。新开会话、加载用户 Profile 的计时、主动沙箱探测另列为有状态验证，现阶段可记“未测”。把 `docs/windows-global/README.md` §3 的“体检”与关闭 CC Switch 开关的实施步骤分开。新接手者按 Phase 1 清单走一遍，应能在未启动服务、未发起新模型请求、未写宿主配置的情况下交付记录。

### B-02　采集范围大于脱敏记录需要的字段

`docs/VALIDATION_PLAN.md:44–53` 要求查看 `git config --global --list`、代理环境、Codex 配置及 `CODEBUDDY_*`。`ROADMAP.md:32` 只约定最终记录脱敏。全量 Git 配置可能包含带认证信息的 URL 或 HTTP 头，代理 URL 可含口令，通配环境和 MCP 配置可含令牌。等输出进入会话或日志再删，已经晚于披露。本轮只检查了清单文本。

**关闭条件**：在同一清单列出实际需要的字段，限制读取和输出的范围。Git 只取三个缓存开关及必要的作用域，代理只记是否设置，用户名只记是否含非 ASCII，沙箱只记模式与策略状态，双端配置目录只记是否分离。路径用 `%USERPROFILE%` 等占位符。用包含虚构口令的输入验收，命令输出与最终记录均不应出现该口令；未安装、无权限、无法判断分别留值。

## 2. Challenge · 证据、分级与行为

### CH-01　Codex 的自检命令会误报；配置键需要区分事实和取值建议

`docs/harnesses/codex.md:11–13,21–39,48–52`、`research/EVIDENCE_LEDGER.md:77`、A-09。原稿将 `$LASTEXITCODE` 接在 `echo MXC_OK` 的同一行。PowerShell 在启动外部程序前就展开变量。本轮用无副作用的 `cmd.exe` 验证了同一写法：前一个进程退出 7，下一条实际输出 `REVIEW_OK 7`，其真正退出码为 0。应按官方示例分两条语句，先执行探测，再立即取本次退出码。官方示例适用于 CLI 0.162.0 起，只能证明该配置下这次命令启动成功；它执行的是 `cmd.exe`，无法验证 `pwsh` alias。此项随 B-01 移到主动验证。[Windows 沙箱与官方探测](https://learn.chatgpt.com/docs/windows/windows-sandbox)

| 核查对象 | 依据与应修订的口径 |
|---|---|
| `unified_exec`、Code Mode | CLI `rust-v0.174.0` 的 `unified_exec` 和 `code_mode_host` 均默认启用，独立的 `code_mode` 标志默认关闭。同一标签的 unified-exec 实现明确处理 Windows 沙箱及 MXC 分支，L11“Windows 沙箱下回落经典执行路径”不能泛化。区分 CLI 标签、Desktop 发布渠道及托管策略。[功能定义](https://github.com/openai/codex/blob/rust-v0.174.0/codex-rs/features/src/lib.rs) · [执行器实现](https://github.com/openai/codex/blob/rust-v0.174.0/codex-rs/core/src/tools/runtimes/unified_exec.rs) |
| `allow_login_shell`、`agents.enabled`、`agents.max_concurrent_threads_per_session` | 均有正式配置依据。禁止 login shell 会跳过依赖它加载的工具环境；并发上限计算派生线程，排除主线程。固定为 2 是团队选择，需按任务核对。键存在可列 A；论文中并发成本证据没有验证 2 是普遍最优值。[配置参考](https://learn.chatgpt.com/docs/config-file/config-reference) · [HarnessTax 研究范围](https://arxiv.org/abs/2612.05657) |
| `features.prefer_mxc`、`windows.sandbox` | 原稿的 24H2/25H2 最低构建号有官方依据。独立 CLI 默认关闭偏好，消费版 Desktop 可自动偏好；实际选择还取决于原生能力和管理策略。自动选择时才可能使用既有后端，显式选择 `mxc` 遇不可用或被禁止会失败，运行中命令失败也不触发回退。[Windows 沙箱](https://learn.chatgpt.com/docs/windows/windows-sandbox) |
| `[permissions]`、审批与 `[profiles]` | 新权限配置通过 `default_permissions` 选择档案，应检查所有已加载层与 CLI 覆盖。旧沙箱配置与新档案不能叠加。当前配置参考不支持用户直接设置 `approval_policy = "untrusted"`，项目的 `trust_level` 是另一字段。#14456 中维护者说明只在考虑弃用配置 profiles；将“将弃用”改为“尚未正式弃用”，核对具体字段。[权限档案](https://learn.chatgpt.com/docs/permissions) · [配置参考](https://learn.chatgpt.com/docs/config-file/config-reference) · [维护者说明](https://github.com/openai/codex/issues/14456) |
| `tool_output_token_limit`、MCP 等待时间 | 前者控制单条工具输出存入历史的预算；0.174.0 的模型目录可见 10,000-token 条目。EXP-02 应记下模型、有效默认值和显式覆盖。L48 的 1,000 ms “宽限”未标明具体键或阶段，官方每服务 `startup_timeout_sec` 默认 10 秒。分别给出来源，避免把两者当同一超时。[固定版本模型目录](https://github.com/openai/codex/blob/rust-v0.174.0/codex-rs/models-manager/models.json) · [配置参考](https://learn.chatgpt.com/docs/config-file/config-reference) |

### CH-02　六端基线有两处与项目红线方向相反的指引

Antigravity（`docs/harnesses/antigravity.md:39`）和 ZCode（`docs/harnesses/zcode.md:29,42`）推荐将初筛或子任务转交 Flash/Flash Lite，或在简单问答临时切思考强度。将这些作为优化手段与 `AGENTS.md:8` 冲突。保留任务拆分和并发控制，沿用用户已选模型等级与思考强度。这一冲突在 C-01～08 中没有记录。

`docs/VALIDATION_PLAN.md:24` 的“删除 `regex:` deny”可被读作移除拒绝规则；`docs/harnesses/antigravity.md:22` 实际要求**添加拦截危险删除操作的拒绝规则**。请直接写明添加方向，保留已有保护。Google 文档支持 Windows 上按整行作正则匹配；这两条例子仅覆盖匹配到的命令，仍须保留沙箱与审批。[Google 权限规则](https://antigravity.google/docs/permissions/) · [Windows AppContainer 前提](https://antigravity.google/docs/sandbox/)

### CH-03　其余四端的触发条件和适用版本

| 专项与定位 | 独立核查与建议 |
|---|---|
| Claude Code，`docs/harnesses/claude-code.md:12–32`、A-08 | #81519 的 2,343→175 ms 来自 CLI 2.1.220 的特定 Git Bash 快照。原文已列可复现步骤，按 C/C+ 保留；在文档基准 2.1.337 上是否仍命中未知。先确认工具链依赖、相同快照症状和 Git Bash 可用，再决定是否关闭 PS 工具或改 `.bashrc`；`idleCompaction` 另判。原生 Windows 缺少内置 Bash 沙箱、WSL2 的依赖及文件工具边界有官方依据。[原始 Issue](https://github.com/anthropics/claude-code/issues/81519) · [Claude 沙箱文档](https://code.claude.com/docs/en/sandboxing) |
| DeepSeek Harness，`docs/harnesses/deepseek-harness.md:17–33`、A-11 | `0xC0000142` 是 DLL 初始化失败的结果。#12783 列出调查和环境假设，单次失败不足以确认 GPO/CNG，成功也只证明该次调用通过。把预览版本、GUI/控制台、预设、沙箱和已有日志列在症状旁；保留有条件的路由，撤回“消除 100%”与按单个退出码决定迁移的承诺。[DSH #12783](https://github.com/deepseek-ai/deepseek-harness/discussions/12783) · [持久化 PTY 报告](https://github.com/deepseek-ai/deepseek-harness/discussions/14642) |
| ZCode，`docs/harnesses/zcode.md:23–36`、C-05、A-12 | #466 的复现环境为 Windows 10、ZCode 3.10.2 和 Git Bash。报告者验证了切 CMD 的临时解法。用户名标记可作排障线索，不能单独证明 3.18.2+ 故障。建议仅在相符环境实际出现 127 时给出可回退方案；500K 窗口和记忆偏好独立评估。[ZCode #466](https://github.com/zai-org/feedback/issues/466) |
| WorkBuddy，`docs/harnesses/workbuddy.md:12–33`、A-13、EV-H13 | 桌面端未知 Shell 与 Code CLI 的配置已分开。官方说明 60/90 天保留期只作用于其后新建任务，期满会清理对话；已保存到工作空间的任务例外。把开关拨回不能恢复已清理记录。“可选期限”可列 A，“60/90 天适合全员”属于留存决策，应退出完全可逆的 L1。区分用户选择、CLI 参数存在和收益。[WorkBuddy 系统设置](https://www.workbuddy.ai/docs/zh/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/System-Settings) |

### CH-04　八项冲突的逐项裁定

以下行号对应 [研究索引](../../research/INDEX.md) L38–45。R1–R3 行号按原档，R4 行号按派生正文。

| ID | 对照证据 | 审查判断 |
|---|---|---|
| C-01 | R1 L5、13 的“未核实”；R4 L15 及来源 11、19。 | 接受存在性纠正。上游区分已注册 adapter、可运行单元和仍需实机 smoke 的单元；可复用方法，不能充当跨平台性能结论。[上游 README](https://github.com/LittleMeHere/agent-shell-context-bench) |
| C-02 | R3 L180–182 与 R4 L35、77–83、116。 | 接受开放裁定。Codex #26803 在同一机器、0.148.0 的两个绝对路径成功，报告者明确没有在 0.146/0.147 重测 MSI。把 EV-PS03 的强归因限于该窗口；单机结果按 C+。[原始对照及限制](https://github.com/openai/codex/issues/26803) |
| C-03 | R1 L4、R2 §4/§6，R3 L408–414，R4 L120–132。 | 接受 ADR-001/002 的分层取舍。其依据是项目范围和实施成本，尚无团队全体的收益测量。 |
| C-04 | R1 L294、R3 L268–275，R4 L45。 | 支持先保留原生入口、再按症状分流。两类宿主故障可产生同一码，CH-03 的因果限制须回流到索引。 |
| C-05 | R1 L340–344 已分本地与远程轨，R3 L300、305、312。 | 两种工作区是互补场景。索引遗漏 R1 的本地轨，且从 3.10.2 个案推导了用户名硬规则。按 CH-03 收窄。 |
| C-06 | R2 L93–101 的仓库级契约，R3 L140–155 的用户级模板。 | 接受作用域划分。仓库的行数上限是维护约束，“12 行”不构成跨工具的最优长度证据。 |
| C-07 | R1 L83–92 已用 `dropCache`，R2 L143、275 对特定内存压力和 systemd/Docker 情况作补充。 | “统一 8–16 GB，禁 gradual/零 swap”过强。微软默认 swap 随宿主内存变化；#40420 的原报告也包含启用 swap 的情况。保留版本、内存压力与工作负载条件，将 A-14 的固定值移出直接采纳。[微软 WSL 配置](https://learn.microsoft.com/en-us/windows/wsl/wsl-config) · [WSL #40420](https://github.com/microsoft/WSL/issues/40420) · [WSL #10675](https://github.com/microsoft/WSL/issues/10675) |
| C-08 | R1 L47、R2 L262–268、R3 L84，R4 L49。 | 接受对极值的限制。324 个会话来自同一审计环境，按 ADR-004 给该样本 B− 合理；跨六端“缺工具会迫使退化”的外推仍待验证。多个 R 文档转引同一次实测只算一个来源。[324 会话原帖](https://discuss.ai.google.dev/t/windows-feedback-5-harness-runtime-bottlenecks-observed-across-324-antigravity-sessions-with-before-after-benchmarks/207027) |

### CH-05　证据台账和三桶分类

[证据台账](../../research/EVIDENCE_LEDGER.md) 有 41 项（G 12、T 10、PS 5、H 14）。表中的来源和等级常覆盖整行，缺少逐断言的版本窗口。例如 EV-PS01 的发布与安全公告可列 A，EV-PS02 的“未找到端到端证据”应标检索范围，EV-PS05 的隔离方法是项目设计决定。EV-H13 将官方选项与留存策略同列 A。优先对会改变动作的行拆成“事实／实测／团队选择”，记录来源、观察版本、最后核验日期；尚未证实的外推标 D。A-07 引用 EV-T08 的 B−/C+，不宜把整组简写为 A/B。

- **Bucket A**：原生工具可用性和保留沙箱可直接采纳。A-01/02/04 的全局搜索语义、Python 编码和 Git 配置会影响现有调用者。`docs/windows-global/README.md` §2 的清空变量、删文件、还原为 `Undefined` 或 `--unset` 只在先前没有相应设置时才恢复原状。保留原值及作用域，再决定是否落地。A-08～14 的症状性规避及用户偏好按 CH-01～04 处理。
- **Bucket B**：修订 B-01、B-02 后可做被动清点。`Get-Command` 获取候选路径，当前 `$PSVersionTable` 属于当前进程；不能为所有候选或六端执行器赋同一版本。安装形态应对照包注册／安装元数据和路径，证据不足记“未知”。专题 L20 用“仅保留”描述 Windows 安装方式，L68 却列出 `dotnet tool`；明确区分官方 MSI/MSIX/ZIP 发布包与其他安装渠道。[微软 Windows 安装说明](https://learn.microsoft.com/en-us/powershell/scripting/install/install-powershell-on-windows)
- **Bucket C**：保留“会改变推荐才做”的触发门槛与质量否决条件。跨应用的新会话不能保证前缀缓存已冷。配对保持任务、模型、思考强度与权限一致，交替 A/B 顺序，记录实际缓存命中与波动。缺成本或质量证据时允许“证据不足”，避免少量任务直接变成团队默认。

| 实验 | 独立审查与最小修订 |
|---|---|
| EXP-01 | 同架构、self-contained ZIP、绝对路径、同参数与沙箱可比较两个**发行运行时组合**，.NET 10/11 仍随版本变动。封装组在同一 7.6 补丁比 MSI/MSIX/ZIP，在同一 7.7 补丁比 MSIX/ZIP；7.7 的 MSI 标为“不提供”。MSIX alias 与包内实际路径分列。 |
| EXP-02 | 先记录有效默认值，再更改一个上限。三个相同长日志任务各自配对，评分检查是否遗漏决定性的错误信息。阈值只用于该工作流。 |
| EXP-03 | 只变 PS 工具是否暴露，保持 Git Bash 路径一致。`workbuddy.md:40` 又给 B 组加路径锁定，还列出继续保留双 Shell 的备选；必要时另做一对。 |
| EXP-04 | 每款 Harness 内分别配对；查明两预设还改变哪些工具或插件，无法固定时只对完整预设下结论。按固定清单逐项核对提取结果和遗漏。 |
| EXP-05 | 文件系统、OS、GPU-PV、驱动与工具链同时变化，整体对照只支持部署组合选择。若要判断 Dev Drive，另在同一 Windows 上比较 NTFS/ReFS 的同一 I/O 任务；LSP 单独配对。GPU 紧显存问题仅在该决策被触发时再测。 |

**账单口径**：`docs/VALIDATION_PLAN.md:64–69` 列出四类 token 且保留质量门槛，仍缺供应商字段映射。OpenAI Responses 的 `input_tokens` 包含缓存部分，支持单列缓存写入的模型要扣除对应读写再计算普通输入费；Anthropic 的 `input_tokens` 已排除缓存创建及读取。按实际提供商、模型、缓存时长、计费日期和工具调用费分别核算。订阅额度、按单价估算和可核对的实际账单分开记录；只有估算时，判据也应标为估算降幅。[OpenAI 缓存字段](https://developers.openai.com/api/docs/guides/prompt-caching) · [Anthropic 缓存字段](https://platform.claude.com/docs/en/build-with-claude/prompt-caching)

## 3. Suggestion · 维护与冷恢复

- **S-01　减少重复维护。** 写入本报告前共 32 个文件，含 29 份 Markdown；没有运行框架或构建依赖。主要维护负担是同一结论在索引、台账、验证计划和专项文档重复出现。可让台账负责证据和版本窗口，专项负责动作及回退，计划用 ID 引用。保留当前目录即可。
- **S-02　补齐接手后的退出条件。** 本轮按 [项目规范](../../AGENTS.md) → [状态](../../STATUS.md) → [交接单](../CODEX_REVIEW_HANDOFF.md) → [路线图](../../ROADMAP.md) 与 [验证计划](../../docs/VALIDATION_PLAN.md) 实走，能定位七项任务、授权点、证据及报告落点。走到 Phase 1 时，路线图 L32–33 要求六端都有实机版本，却没有“未安装／不可读／未测”的退出规则，也没指明脱敏记录落点。`.gitignore` 已预留 `local-snapshots/`；在现有计划内指定原始记录与可分享摘要的边界，每行写“入口、版本来源、结果、证据范围”，即可交接，无需新增采集平台。
- **S-03　澄清两处归档用语。** [MANIFEST](../../research/raw/MANIFEST.md) L12 与 [研究索引](../../research/INDEX.md) 对 R4 使用“39 组引用”。宜在下游索引注明“38 组正文引用 + 1 条来源脚注”。[派生版](../../research/derived/R4_reuse-and-powershell-7.6-7.7-verification.md) 正文的 `[1][2]` 属于可按编号查找的文本，不是可点击的逐句脚注。原档无需重写。

## 4. Confirmed Strengths · 已核实的结果

| 审查维度 | 可复核结果 |
|---|---|
| 1 · 原始资产与引用 | 重算四份档案的字节数与 SHA-256，逐项匹配 MANIFEST L9–12。R1/R2/R3 分别为 765,216／829,203／440,827 字节，引用区 137／243／136 个 URL，文末 4／6／5 个内嵌 PNG；正文取证跳过图片行。R3 标题与“Windows 原生收束”相符，R4 为 241,400 字节的 JSON。本轮可证明现存档案与清单一致；归档前副本未独立取得。 |
| 1 · R4 派生保真 | 从 JSON 的 `widget_state.report_message.content.parts[0]` 复原。38 处内联标记均与元数据偏移吻合；按各组主来源及支持来源顺序去掉跟踪参数、组内去重后生成 70 个编号，与派生版逐处相同。20 个去重 URL 及标题齐全，来源脚注的 4 个 URL 已包含；剥离派生说明、来源表与首尾空白后，重建正文逐字符相等，私有区标记残留 0。原 JSON 另有 74 条检索记录。 |
| 2 · 冲突与等级 | C-01～08 均已对照，见 CH-04。最需要收窄的是 C-04/05 的个案归因及 C-07 的固定参数。 |
| 3 · PowerShell 中立性 | 逐读专题、ADR-003、全局、Codex 与 DSH 指南。卸载 MSIX／降级 7.6 在现行指引中仅作为历史主张或被否决的方案。7.6 LTS 生命周期、7.7 STS/.NET 11、7.7.0 起无 MSI、有条件的 7.6.10 安全修复水位可分别核对；它们不足以判定本机性能优劣。[微软生命周期](https://learn.microsoft.com/en-us/lifecycle/products/powershell) · [7.7 GA](https://devblogs.microsoft.com/powershell/announcing-powershell-7-7/) · [安全公告](https://github.com/PowerShell/Announcements/blob/main/pwsh/2026/11/CVE-2026-121675.md) · [安装说明](https://learn.microsoft.com/en-us/powershell/scripting/install/install-powershell-on-windows) |
| 4 · 三桶与实验 | A/B/C 分阶段、按需触发、优先复用上游、锁定模型和任务质量的框架可保留；五项实验及成本计算的具体修订见 CH-05。 |
| 5 · 六端专项 | 六份文件均将研究版本与本机待填项分列。Codex 五个指定键及执行器见 CH-01，其余五端逐款见 CH-02/03。 |
| 6 · 轻量架构 | `AGENTS.md` 实数 35 行。根 `CLAUDE.md` 仅有 `@AGENTS.md`、空行与说明注释，导入目标存在；无同级 `GEMINI.md` 或 `CODEBUDDY.md` 副本。此为仓库结构验证，各端实际加载情况属于研究基线 / 待本机核查。 |
| 7 · 冷恢复 | 审前复核项目维护 Markdown（含 MANIFEST、派生版，排除三份历史报告正文）中 85 处行内相对文件链接，目标全部存在。新会话能找到入口和原档，现行 Phase 1 执行边界与结果落点仍须按 B-01/B-02、S-02 补齐。 |

**核验说明**：初次解析 R4 时，把 39 条元数据都当成带 `items` 的正文引用，遇到来源脚注时报 `KeyError: 'items'`。按实际类型分流重跑后，正文、脚注和来源清单均已核对。外部资料采用上文列出且实际取得的页面或固定版本源码；未逐一验证三份历史报告中的全部外链。

**回流**：负责人可在状态台账对 B-01、B-02 分别登记修订位置与验收结果，再申请 Phase 1。CH-01～05 涉及的配置、分级与实验在对应阶段实施前响应；本报告保留独立审查时的原始判断。
