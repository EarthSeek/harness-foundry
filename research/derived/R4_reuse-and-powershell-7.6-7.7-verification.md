> **派生可读版说明（Derived Readable View）**
> - 原始档案：[2026-12-07_R4_reuse-and-powershell-7.6-7.7-verification.raw.json](../raw/2026-12-07_R4_reuse-and-powershell-7.6-7.7-verification.raw.json)（原文件名：7.7 专项核查，完整保留原始 Deep Research JSON、全部 content_references 与 74 条检索记录）
> - 本文件仅将原始 JSON 的 Markdown 正文提取并把内联引用标记无损还原为文末编号来源列表，未改动原报告任何观点或措辞。

# Windows AI Agent 执行优化：已有成果复用与 PowerShell 7.6/7.7 专项核查

## 结论先行

这次聚焦检索后，可以把问题收得很窄：**目前没有可靠证据证明 PowerShell 7.7 在 AI Agent/Harness 场景下“普遍比 7.6 更慢、更容易失败”**。现有公开证据反而表明，很多被归因于“PowerShell 版本”的故障，实际根因是 **安装封装方式（MSIX/WindowsApps alias）、Harness 的沙箱/进程创建实现、PTY/ConPTY、交互式 PSReadLine、ExecutionPolicy/Profile、Shell 解析路径** 等。把这些问题统一归结为“7.7 不如 7.6”是不成立的。 [1][2][3][4]

不过，对于你要做的**团队 Windows Agent 基线**，PowerShell **7.6.10 LTS 目前确实是更保守、更容易标准化的选择**，原因不是它已经被证明更快，而是它属于 LTS、截至 2026 年 11 月 10 日已有较长的 servicing 历史、仍提供传统 MSI/WiX 安装包，而 PowerShell 7.7.0 是刚于 2026 年 11 月 10 日 GA 的 STS 版本，并且从 7.7 开始 Windows 不再提供 MSI，只提供 MSIX/ZIP 等形式。 [5][6][7][1]

因此，现阶段不值得为团队专门重新开展“大型 7.6 vs 7.7 性能 Benchmark”。**更值得直接标准化的是：检查实际 `pwsh.exe` 路径和安装类型、避免 Harness 误用 WindowsApps alias、非交互 Agent 命令尽量避免加载 Profile/PSReadLine、提供 `rg`/`fd` 等高效检索工具，并针对各 Harness 的已知 Windows 执行器缺陷做条件化处理。**微软官方的 PowerShell 启动故障文档本身也把启动过程拆成进程创建、SessionState 初始化和 Profile 处理，并明确建议用 `-NonInteractive` 隔离交互式 PSReadLine 等因素。 [8][9][10]

现成开源项目方面，**没有发现一个已经成熟到可以直接 fork 后覆盖 Codex、Antigravity、DSH、Claude Code、ZCode、WorkBuddy，并同时提供 Windows 全局 L1/L2/L3、兼容性矩阵和可靠实测结果的项目**。但已经存在几个可以复用的重要“轮子”：`agent-shell-context-bench` 可以直接复用其实验设计与 Harness/环境 adapter；Google Antigravity 社区的 324 会话 Windows 审计可以复用其瓶颈分类和测试方式；微软官方 PowerShell 文档可以直接作为全局诊断规范。你真正需要自建的只是一个很薄的**团队适配层和证据索引层**，而不是重新开发 Agent Benchmark 平台。 [11][10][8]

### 证据等级

本文把证据粗分为四级：**A** 为官方产品文档、release、生命周期及官方源码；**B** 为有明确控制变量或大样本、可检查方法的公开实测；**C** 为可复现但主要来自单机/单 Issue 的工程报告；**D** 为一般社区经验。GitHub Issue 即使位于官方仓库，也不自动等于官方结论；如果结论主要来自用户复现，仍按 B/C 处理。

## PowerShell 7.6 LTS 与 7.7 STS：真正已经知道什么

截至 2026 年 12 月 7 日，PowerShell 7.6 是 LTS 分支，官方生命周期到 2028 年 11 月；7.7 于 2026 年 11 月 10 日 GA，是基于 .NET 11 的 STS 版本。7.6 当前实际发布补丁已经到 **7.6.10**，同样于 11 月 10 日发布；微软安全公告明确指出 7.6 分支低于 7.6.10 的版本受 CVE-2026-121675 影响，而 7.7.0 已包含修复。因此如果采用 7.6，团队基线不应停留在此前报告经常出现的 7.6.2、7.6.4 或 7.6.6，而应至少采用 **7.6.10**。 [6][12][5]

7.7 的官方发布说明没有把它描述为性能退化版本，相反列出了若干 startup、文件系统、tab completion 和可靠性修复。因此没有官方依据支持“7.7 引擎整体比 7.6 慢”这个判断。另一方面，7.7 确实带来了行为变化和 breaking changes，例如部分 cmdlet 参数行为及 `New-Guid` 默认行为变化，这些会增加团队自动化脚本升级时的兼容性测试需求。 [7][13]

真正需要高度关注的是**封装形式变化**。微软 Windows 安装文档明确说明，从 PowerShell 7.6 起 WinGet 默认安装 MSIX，而从 **7.7.0 开始不再提供 MSI 包，WinGet 只能安装 MSIX**；官方同时说明 MSIX/Store 安装存在若干限制，而 ZIP 仍适合 side-by-side 或多版本场景。 [1][14]

这对 Agent 很重要，因为 Codex Windows 已经出现过与 `Microsoft\WindowsApps\pwsh.exe`、MSIX/App Execution Alias 和沙箱启动组合有关的真实故障。Codex 官方仓库 Issue #26803 中，一组复现显示 MSI/WiX 版 `pwsh.exe` 可规避问题；后续更细的 A/B 又证明其中一部分其实是 **Codex 0.146/0.147 的沙箱回归**，在 0.148.0 已修复，并且 0.148.0 对 MSIX 和 MSI 的绝对路径都成功。因此这个案例恰好说明：**不能把故障简单归咎于 PowerShell 版本或 MSIX 本身。**  [2]

Codex 另一个 Windows Issue #18937 给出了更清楚的根因：Codex 可能解析到 `%LOCALAPPDATA%\Microsoft\WindowsApps\pwsh.exe`，导致外层 shell 在沙箱阶段就失败；关闭该 alias 后回退至 Windows PowerShell 5.1 能工作，改为真正位于 `C:\Program Files\PowerShell\7\pwsh.exe` 的 MSI 安装也能工作。该 Issue 提议 Codex 使用经过验证的 PowerShell discovery，而不是简单 PATH-first。这个问题与 PowerShell 语言性能几乎无关，而是**可执行文件发现和沙箱 spawn** 问题。 [9]

关于启动性能，目前能找到的 PowerShell 官方仓库性能 Issue 主要显示的是**发布形态差异**而不是 7.6 vs 7.7：PowerShell #27837 在 Windows 上测得 7.6.4 的 framework-dependent build 启动显著慢于 self-contained build，报告样本为约 418 ms 对 190 ms；该 Issue 尚在维护者审查中。这再次说明，对 Agent 高频启动而言，binary packaging/runtime 形态可能比 7.6/7.7 大版本号更重要。 [15]

**结论：目前没有可信的“7.6.10 vs 7.7.0 AI Harness 端到端 A/B”公开结果。** 因此，“7.6 更快”尚未成立；“7.6 当前更适合作为保守团队基线”则有充分工程理由，主要来自 LTS、成熟度、MSI 可选性和更低的迁移变量，而不是性能优势。证据等级：生命周期和安装差异为 **A**；“适合作为保守基线”属于基于 A 级证据的工程推断。

## DSH 与 Harness 故障：已经可以排除哪些错误归因

此前提到的 DSH Discussion **#14642 确实存在**，发布于 2026 年 12 月 1 日。环境是 DSH Desktop 0.2.2-rc.5、PowerShell 7.7.0。persistent `pwsh` PTY 在启动时卡在 Microsoft publisher trust prompt，造成 `PERSISTENT_PWSH_TIMEOUT`。但报告给出的根因不是 7.7 引擎错误，而是 DSH persistent executor 以交互模式启动 `pwsh -NoLogo -NoProfile`，从而进入 PSReadLine/签名信任交互路径；加入 `-NonInteractive` 后受控复现不再出现该 prompt。 [4]

更关键的是，PowerShell 官方仓库早在 2024 年的 Issue #24122 就有 **PowerShell 7.4.4 + AllSigned + PSReadLine** 启动时弹出 Microsoft publisher trust prompt 的记录。因此 #14642 不能作为“7.7 特有回归”的证据。它支持的是另一个更通用的结论：**Agent 的非交互命令执行器不应该无必要地进入交互式 PSReadLine 路径。**  [16][4]

DSH **#12783 也确实存在**，其环境是 PowerShell 7.6.6，但 `workspace-write` 下所有 shell 命令在启动前就以 `0xC0000142 / STATUS_DLL_INIT_FAILED` 失败。关联的 #8991 已复现到 Windows PowerShell 5.1 和 PowerShell 7.6.6，因此该问题与 7.6 本身无关；相关工程分析把根因指向 DSH Windows ACL sandbox、GUI-subsystem host 与 console inheritance/process creation 的组合。 [17][3][18]

因此，DSH 的两个重要 Windows 故障恰好说明了为什么不值得重做“PowerShell 大版本大战”：一个主要是**interactive PTY/PSReadLine/trust prompt**，另一个主要是**sandbox host/process creation**。它们分别在 7.7 和 7.6 环境出现，却都不能证明某个 PowerShell 大版本整体更差。证据等级均为 **C+**：有清晰环境、复现和机制分析，但并非 DSH 官方正式发布的兼容性保证。 [4][18]

Antigravity 方面，目前最有价值的公开资料不是 7.6/7.7 对比，而是一份基于 **324 个真实 Windows 会话、50,832 steps、33,136 tool calls** 的社区审计。其数据发现默认 Windows PowerShell 5.1 引发了 121 次 quoting/bashism 类错误和 33 次 ExecutionPolicy 阻塞；缺少 `rg`/`fd` 时，大量搜索退化为 `Get-ChildItem -Recurse` 和 `Select-String`。作者的五次中位数 A/B 在同一只读仓库上验证了输出 SHA-256 一致性，并测得 `fd`/`rg` 相比 PowerShell 递归检索有数量级优势。作者同时明确声明所有数据来自单一 Windows 开发机，因此不能把具体倍率推广给所有环境。 [10]

这份 Antigravity 数据的价值在于，它已经足以支持一个团队级别的 **L1 结论：不要让 Agent 因缺少成熟搜索工具而被迫用 PowerShell 做大规模递归文本搜索。** 但它不支持“所有 Agent 都应切换到某个特定 PowerShell 小版本”。证据等级可评为 **B-**：样本量大、数据结构清楚、有局部 A/B，但单机、单 Harness，且不是 Google 官方性能报告。 [10]

## 已有项目中哪些值得直接复用

最值得复用的是 **`LittleMeHere/agent-shell-context-bench`**。它采用 MIT 许可证，已经实现 Claude Code、Codex 和 Antigravity CLI adapter，以及 Windows PowerShell 5.1、PowerShell 7、WSL2、Linux、macOS 的环境适配器；方法学已经预注册，包含 7 个 model-harness 配置、5 个执行上下文和 14 类任务。 [11]

但它目前**不能作为现成结论来源**。仓库仍明确标记为 pre-registered，部分真实 CLI smoke test 和正式数据采集仍是 pre-data obligation；其 Windows PowerShell 7 环境固定的是 **7.6.2**，并没有 7.7 对照。因此它最适合被你们**引用或 fork 其中的 runner、adapter、任务定义、日志格式、统计方法**，而不是再自己造一套 Benchmark 框架；也不应宣称它已经证明 Windows/PowerShell 比 Linux/bash 差。 [11][19]

另一个找到的项目 **`agentic-workstation-optimizer`** 采用 MIT 许可，面向 Windows 10/11，并声称兼容 Claude Code、Antigravity、Codex 等 Agent。它确实已经实现备份/回滚要求、安全策略和大量 PowerShell 脚本。 [20]

不过它不适合作为你们团队仓库的直接基础。它的范围远远超出“减少 Agent 与 PowerShell 博弈”，包含 Ultimate Performance、电源调度、NIC buffer、Nagle、NTFS 8.3/LastAccess、GPU HAGS、RAM trimming 等大量系统级 tweak。这些改变的风险面和适用条件与 Agent Shell 兼容性完全不同，因此比较合理的做法是**借鉴它的只读诊断、backup/rollback 和文档组织思路，而不是 fork 后运行其优化脚本**。 [20]

微软自身已经提供了相当成熟的 PowerShell startup troubleshooting 文档，包括 process creation、SessionState、Profile、PSReadLine、缓存、离线签名验证等诊断路径。因此你们不需要自己重新发明 PowerShell 启动分析器；团队脚本只需把官方建议自动化成**只读检查**即可。 [8]

目前检索到的其他所谓“AI Agent Windows 优化”仓库，大多是安装器、桌面自动化框架、UI wrapper、MCP server 或个人工作站 tweak 工具，并没有同时具备六款 Harness 覆盖、可靠兼容性矩阵、PowerShell 版本跟踪和控制实验数据。因此**没有一个项目适合直接承担你们完整团队指南的角色**。这是本次检索的负面结果：已有零件很多，但没有完整成品。

## 已经可以直接采纳，哪些只需检查，哪些还需要最小验证

从现有证据看，以下决策已经不值得重新发明实验：

| 建议 | 是否需要重新 A/B | 证据等级 | 处理 |
|---|---:|---:|---|
| Windows Agent 不应依赖 PowerShell 5.1 做大规模递归检索 | 否 | B | 直接把 `rg`，必要时 `fd`，纳入 L1 工具能力要求；具体倍率不写入团队承诺。 [10] |
| 非交互 Agent executor 应避免无必要加载交互式 PSReadLine/Profile | 否，前提是 Harness 支持 | A/C | 作为 Harness 设计/配置原则；不要擅自修改不支持的客户端。 [8][4] |
| 必须记录实际解析到的 `pwsh.exe` 路径 | 否 | B/C | L1 只读检查，特别识别 WindowsApps alias 与 Program Files/ZIP 实体。 [9][2] |
| DSH `0xC0000142` 不应通过降级 PowerShell 来“解决” | 否 | C | 应检查 sandbox/host 模式和 DSH 版本。 [3][18] |
| DSH #14642 不能当成 7.7 全局回归 | 否 | C | 归类为 persistent PTY/interactive startup 问题。 [4][16] |
| Codex WindowsApps/MSIX 问题不能简单归因 PowerShell | 否 | B/C | 先检查 Codex 版本、sandbox 版本、shell discovery 和 alias。 [2][9] |
| 团队把 7.6.10 LTS 作为保守基线 | 无需性能 A/B即可采用，但要表述为“兼容性基线” | A + 推断 | 合理；不能写成“已证明更快”。 [6][5] |
| “7.6.10 比 7.7.0 更快/更省 Token” | **需要** | 无可靠证据 | 如确实影响决策，只做极小的本机 Harness A/B。 |
| “7.7.0 的 MSIX 一定导致 Codex/Agent 失败” | **不成立** | B/C | Codex 0.148 已有对 MSIX 和 MSI 均成功的复现。 [2] |

因此，你真正还需要自己测的内容已经很少：**只有那些会改变团队推荐、而公开资料又没有答案的 Harness × PowerShell 组合。** 例如，如果你们准备明确写“Codex 建议 7.6.10 而不是 7.7.0”，才需要在同一 Codex 版本、同一 install form、同一 PATH、同一 sandbox、同一 Profile/PSReadLine 条件下做一个小型 7.6.10/7.7.0 A/B。否则没有必要。公开资料目前并不支持预设结果。 [2][8]

同样，**不要把 MSI vs MSIX 和 7.6 vs 7.7 混成一个实验**。因为 7.7 已无 MSI，直接拿“7.6.10 MSI”对“7.7.0 MSIX”测出的差异会同时包含版本、.NET 10/11、安装封装、App Execution Alias 和路径解析等多个变量，无法归因。微软安装文档明确显示这些安装形态本身就不同。 [1][14]

如果真要隔离 PowerShell engine 版本，应该用 side-by-side ZIP/self-contained 构建并通过绝对路径启动；ZIP 正是微软文档建议用于 side loading 和多版本并存的方式。然后另做“团队真实安装方式”的端到端测试，把后者视为**环境 bundle 测试**，而不是纯版本测试。 [1]

## 最小自建范围：不要再造 Benchmark，只建团队薄层

基于这次检索，我会改变之前“新建一整套 Windows Agent Optimization 工具项目”的定位。

你们**仍然值得有一个团队仓库**，但它应该是一个 **thin layer**，而不是新的优化框架。

最合适的职责是：

| 你们自己维护 | 直接复用/引用上游 |
|---|---|
| EarthSeek 团队 L1/L2/L3 推荐 | PowerShell 官方 lifecycle / install / startup diagnostics |
| 六款 Harness 的版本适用表 | Harness 官方 Issue、release、文档 |
| 极少量只读环境检查脚本 | PowerShell 官方诊断方法 |
| 实际 `pwsh` 路径、安装方式和版本检测 | Windows/PowerShell 自带命令 |
| 团队实测结果 | `agent-shell-context-bench` 的任务、adapter、日志和分析框架 |
| 你们遇到的真实兼容性回归记录 | 上游 issue/discussion |
| 不同组员验证后的兼容性矩阵 | Antigravity 324-session audit 等外部实证 |
| “已知失效/已修复”历史记录 | 上游 changelog / GitHub issue |

`agent-shell-context-bench` 是目前最值得**引用、贡献或局部 fork**的项目，因为它已经替你们完成了最容易重复造轮子的部分：Agent adapter、OS/shell abstraction、任务定义、不可变日志、统计分析结构和实验方法，而且是 MIT 许可证。你们如果以后确实需要扩展 DSH、ZCode、WorkBuddy，优先考虑向它贡献新的 adapter 或维护一个很薄的 fork，而不是另起一套测试 Harness。 [11]

但目前甚至**不需要立刻 fork**。因为它的正式结果尚未发布；先把它作为 `upstream benchmark dependency/reference` 更合理。等你们真正需要新增 DSH/PTC 或 PowerShell 7.7 cell，再判断贡献上游还是 fork。 [11]

对于 `agentic-workstation-optimizer`，建议只引用，不作为依赖，更不要把它的系统调优脚本纳入 L1。其 MIT 许可和 rollback 设计值得借鉴，但其大量 OS、网络、GPU 和注册表 tweak 超出了你们“更少失败、更少 Token、更快 Agent”的最小目标。 [20]

## 最终建议

你现在已经可以停止围绕 **“PowerShell 7.6 还是 7.7”** 做大范围调研。

对于团队第一版，我建议把 **PowerShell 7.6.10 LTS 作为“兼容性优先的推荐基线”**，但文档必须明确写：**不是因为它被证明比 7.7 快，而是因为它的 LTS 生命周期、成熟度以及仍可选 MSI/ZIP 的部署条件更适合当前多 Harness Windows 环境。** 7.7.0 列为“支持但需要关注 MSIX/新行为和 Harness 兼容性”的新版本，而不是“不推荐版本”。 [6][1][7]

PowerShell 7.6 用户则应使用 **7.6.10**，而不是停留在 7.6.6 等旧补丁，因为 7.6.10 包含截至 2026 年 11 月的安全修复。 [12][6]

团队 L1 的真正重点应放在 `pwsh` 实际解析路径、安装类型、Agent 实际执行器、`-NonInteractive/-NoProfile` 适用情况、`rg`/`fd` 可用性以及 Harness 已知 Windows regression 上，而不是追求某个所谓“最快 PowerShell”。这些问题已经有相当充分的公开证据，不需要你们重新证明。 [8][10][9]

而你提出的团队仓库仍然值得做，但应定义成：

**“Windows AI Agent Compatibility & Practices Layer”**

而不是：

**“又一个 Windows Agent Optimizer / Benchmark Framework”。**

你们真正独有、也真正值得长期维护的资产，是**把 Codex、Antigravity、DSH、Claude Code、ZCode、WorkBuddy 在真实 EarthSeek Windows 工作站上的兼容性证据组织成 L1/L2/L3 可执行建议**；通用 benchmark runner、PowerShell 诊断方法、基础 shell 对照框架，都尽量引用或贡献给现有上游。

这意味着下一步交给本机 Agent 的任务也应该进一步缩小：**先建立已有成果复用清单，检查本机是否命中已知问题，只对“公开资料没有答案且会改变团队推荐”的少数项目做最小验证。** 这样才真正符合“不重复造轮子”的目标。

---

## 原始引用来源（References）

1. [Install PowerShell 7 on Windows - PowerShell | Microsoft Learn](https://learn.microsoft.com/en-us/powershell/scripting/install/install-powershell-on-windows?view=powershell-7.5)
2. [Windows sandbox runner fails with CreateProcessAsUserW failed: 5 on Windows 11 · Issue #26803 · openai/codex · GitHub](https://github.com/openai/codex/issues/26803)
3. [[Bug] workspace-write sandbox: every confined pwsh command exits with 0xC0000142 (STATUS_DLL_INIT_FAILED), no stderr · deepseek-ai deepseek-harness · Discussion #8991 · GitHub](https://github.com/deepseek-ai/deepseek-harness/discussions/8991)
4. [[Windows] Persistent pwsh stalls on the PSReadLine "untrusted publisher" prompt: PTY spawns interactive and never reaches `dsh> ` (root cause + branch with fix) · deepseek-ai deepseek-harness · Discussion #14642 · GitHub](https://github.com/deepseek-ai/deepseek-harness/discussions/14642)
5. [PowerShell - Microsoft Lifecycle | Microsoft Learn](https://learn.microsoft.com/en-us/lifecycle/products/powershell)
6. [Releases · PowerShell/PowerShell · GitHub](https://github.com/PowerShell/PowerShell/releases?after=v0.3.0)
7. [Announcing PowerShell 7.7 GA Release - PowerShell Team](https://devblogs.microsoft.com/powershell/announcing-powershell-7-7/)
8. [PowerShell-Docs/reference/docs-conceptual/dev-cross-plat/performance/startup-performance.md at main · MicrosoftDocs/PowerShell-Docs · GitHub](https://github.com/MicrosoftDocs/PowerShell-Docs/blob/main/reference/docs-conceptual/dev-cross-plat/performance/startup-performance.md)
9. [Windows: Codex can fail to execute any PowerShell shell commands when PATH resolves an unusable pwsh alias · Issue #18937 · openai/codex · GitHub](https://github.com/openai/codex/issues/18937)
10. [[Windows Feedback] 5 harness & runtime bottlenecks observed across 324 Antigravity sessions (with before/after benchmarks) - Google Antigravity - Google AI Developers Forum](https://discuss.ai.google.dev/t/windows-feedback-5-harness-runtime-bottlenecks-observed-across-324-antigravity-sessions-with-before-after-benchmarks/207027)
11. [GitHub - LittleMeHere/agent-shell-context-bench: Pre-registered controlled benchmark measuring AI coding-agent reliability across OS/shell execution contexts. · GitHub](https://github.com/LittleMeHere/agent-shell-context-bench)
12. [Announcements/pwsh/2026/11/CVE-2026-121675.md at main · PowerShell/Announcements · GitHub](https://github.com/PowerShell/Announcements/blob/main/pwsh/2026/11/CVE-2026-121675.md)
13. [PowerShell-Docs/reference/docs-conceptual/whats-new/What-s-New-in-PowerShell-77.md at main · MicrosoftDocs/PowerShell-Docs · GitHub](https://github.com/MicrosoftDocs/PowerShell-Docs/blob/main/reference/docs-conceptual/whats-new/What-s-New-in-PowerShell-77.md)
14. [Install PowerShell 7 on Windows - PowerShell | Microsoft Learn](https://learn.microsoft.com/en-us/powershell/scripting/install/install-powershell-on-windows?view=powershell-5.1)
15. [`Framework-Dependent` pwsh.exe `Startup Time` more than `2x slower` then `Self-Contained` on Windows x64 platform · Issue #27837 · PowerShell/PowerShell · GitHub](https://github.com/PowerShell/PowerShell/issues/27837)
16. [Update PowerShell execution policy code to trust the Windows and Microsoft Certificates by default · Issue #24122 · PowerShell/PowerShell · GitHub](https://github.com/PowerShell/PowerShell/issues/24122)
17. [[Windows][sandbox] workspace-write: every shell command dies at startup with 0xC0000142 · deepseek-ai deepseek-harness · Discussion #12783 · GitHub](https://github.com/deepseek-ai/deepseek-harness/discussions/12783)
18. [Windows desktop: every sandboxed shell command exits 0xC0000142 because the GUI host has no console to inherit · deepseek-ai deepseek-harness · Discussion #12144 · GitHub](https://github.com/deepseek-ai/deepseek-harness/discussions/12144)
19. [agent-shell-context-bench/README.md at main · LittleMeHere/agent-shell-context-bench · GitHub](https://github.com/LittleMeHere/agent-shell-context-bench/blob/main/README.md)
20. [GitHub - AlexDo96/agentic-workstation-optimizer: PowerShell toolkit & AI Agent Skill (Claude Code, Cursor, Antigravity, OpenCode, Codex) to optimize Windows hardware, software, gaming, network throughput, corporate Cloud AI, E2E testing ports, WSL2 & Ollama. · GitHub](https://github.com/AlexDo96/agentic-workstation-optimizer)
