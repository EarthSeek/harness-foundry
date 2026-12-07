# 跨报告证据台账（Cross-Report Evidence Ledger）

本台账是全仓库**证据等级、主张性质与观察版本窗口的单一事实源**（具体落地操作与回退见 `docs/windows-global/` 与 `docs/harnesses/`，实施分桶见 `docs/VALIDATION_PLAN.md`）。

## 证据等级与主张类型说明

- **证据等级**（[`ADR-004`](../docs/decisions/ADR-004-evidence-grading-and-anti-patterns.md)）：
  - **A**：官方产品文档、Release Notes、安全公告、生命周期说明或官方固定版本源码事实。
  - **B**：大样本或控制变量、方法可复核的公开实测或学术研究（单机单 Harness 大样本审计标 **B-**）。
  - **C**：有清晰复现步骤与机制定位的单机/单 Issue 工程报告（官方仓库中主要来自社区复现的 Issue 归 **C / C+**）。
  - **D**：一般社区经验、未经验证的跨 Harness 外推，或待核验推断。
- **主张类型（明确拆分，禁止混为一谈）**：
  - `事实`（官方参数/版本/生命周期/安全公告/源码行为）
  - `实测`（公开论文/审计/单机复现定量数据）
  - `工程设计`（基于事实/方法学的实验设计或架构取舍）
  - `团队选择`（无普适最优常数、结合成本与风险做出的 EarthSeek 默认偏好）

> **跨报告复用计数纪律**：R1/R2/R3/R4 多次转引同一上游帖子或论文仍只算**单一上游来源**。截至本台账更新日（`2026-12-07`），本机已完成 Phase 1 六款 Harness 静态基线清点、Phase 1.5 DSH `0.2.2-rc.1` 配置核查、Phase 2（P2-01～P2-12）受控落地及 Phase 3A/3B 零 API 实证；凡标注 `Local-Check` / `not_tested`（如 Claude Code 进程运行态、Win11 升级后 MXC/AppContainer、需真实 API 的 EXP-02/04）仍保留 **`研究基线 / 待本机核查`** 边界。

---

## 一、Windows 全局与基础设施层（Global Windows Layer）

| ID | 核心主张 | 主张类型 | 证据等级 | 观察版本窗口 / 核验日 | 关键一手来源（去重） | 处理分类与归属层级 |
|---|---|---|---:|---|---|---|
| **EV-G01** | 缺少 `rg`/`fd` 时 Antigravity 单机 324 会话退化为慢速 PS 检索；**本机实测（2026-12-07，`D:\Git\usr\share` 4,051 文件，5 轮）**：`fd 10.5.2` 124.3ms vs `Get-ChildItem` 1,049.4ms（**8.4×**），`rg 16.0.0` 479.3ms vs `Select-String` 6,581.1ms（中位 **13.7×**、P95 **41.0×**），验证 L1 价值并同时证实单机千倍极值不可外推。 | 实测 + 本机复核 | **B-**（外部）/ **C+**（本机 5 轮实测） | 2026-12-07 本机实测 | Google AI Forum `#207027`；[`PHASE3A_EMPIRICAL_REPORT.md`](../docs/PHASE3A_EMPIRICAL_REPORT.md) | `Local-Verified` / **全局 L1** |
| **EV-G02** | `%USERPROFILE%\.ripgreprc`（`--max-columns` + `--max-columns-preview` + `RIPGREP_CONFIG_PATH`）可在不占提示词下限制超长单行输出（可能影响依赖整行输出的现有调用者）。 | 事实 + 工程选择 | **A**（参数存在）/ 工程选择（默认 150 列） | 2026-12-07 核验 | ripgrep 官方文档 | `Direct-Adopt`（留原值） / **全局 L1** |
| **EV-G03** | Windows 本地代码页易致 Python 与 PS 5.1 读写 UTF-8 非 ASCII 乱码；**本机实测（2026-12-07）**：PS 5.1 默认 `Get-Content -Raw` 读 UTF-8 中文返 **`False`**（`gb2312` 损坏），PS `7.7.0` MSIX 与 `7.6.10` MSI 均返 **`True`**（含 Codex `elevated` 沙箱内 `True/17` 无损读取；主机 `chcp` 仍 `936`）；User 级设 `PYTHONUTF8=1` & `PYTHONIOENCODING=utf-8` 实测 `python` 返回 `1 utf-8`。 | 事实 + 本机实测 | **A**（Python 机制）/ **C+**（本机复现与 `#83928`） | 2026-12-07 本机实测 | Python 官方文档；`claude-code#83928`；[`PHASE3A_EMPIRICAL_REPORT.md`](../docs/PHASE3A_EMPIRICAL_REPORT.md) | `Local-Verified` / **全局 L1** |
| **EV-G04** | 默认 `Restricted` 会拦截 `npm.ps1`/`npx.ps1` 等本地脚本（单机 324 会话拦截 33 次）；`CurrentUser` `RemoteSigned` 在保留网络脚本签名要求下放行本地脚本。 | 事实 + 实测 | **A**（策略语义）/ **B-**（拦截样本） | 2026-12-07 核验 | Microsoft PowerShell Execution Policies；Forum `#207027` | `Local-Check` → 按需 `Direct-Adopt` / **全局 L1** |
| **EV-G05** | Git 原生 `core.fsmonitor`、`core.untrackedCache`、`core.fscache`、`core.longpaths` 与 `core.quotepath=false` 可加速 `git status` 并消除 Windows 260 字符截断与中文文件名八进制转义（本机实测 `quotepath=false` 消除 `"\344\270\255..."` 乱码输出）。 | 事实 + 本机实测 | **A**（Git 能力）/ **B**（社区基准） | 2026-12-07 本机实测 | Git 官方文档；[`PHASE2_ROLLOUT_LOG.md`](../docs/PHASE2_ROLLOUT_LOG.md) | `Local-Verified` / **全局 L1** |
| **EV-G06** | `where.exe bash` 首项为 `System32\bash.exe` 时可能引发 ZCode `#335`（冷启 WSL 4.3–6.1s）或 Codex 路径冲突；调整系统 PATH 须评估裸 `bash` 行为变更。 | 实测 | **C+** | 2026-12-07 核验 | `zai-org/feedback#335`；`openai/codex#62995`/`#40328` | `Local-Check` → 条件启用 / **L1 查 / L2 改** |
| **EV-G07** | CC Switch 已知缺陷：`sessionAutoSyncEnabled` 高 CPU（`#9719`）、`claudeConfigDir` 指向 `\\wsl.localhost` 反复唤醒 WSL（`#6975`）、跨 9P SQLite WAL 损坏（`#8205`）、OAuth 反代风险（`#3784`）。 | 实测 / 工程报告 | **C+** | CC Switch `v3.13–v3.20.1` / `v4.0.35`（2026-12-07） | `cc-switch#9719`/`#6975`/`#8205`/`#3784` | `Local-Check`（白名单静态查） / **全局 L1（条件）** |
| **EV-G08** | 跨 9P/DrvFs 存放活跃仓库/依赖树导致 I/O 严重劣化；**本机同语料实测（2026-12-07，4,050 文件）**：WSL2 原生 `ext4`（`fd 16.63ms`、`rg 46.45ms`）比 Win NTFS（`119.83ms`、`479.28ms`）快 **7.2× / 10.3×**，比 `/mnt/d` 9P（`698.98ms`、`4,921.17ms`）快 **42.0× / 106.0×**；Linux `/bin/bash -c` `5.02ms`、`bwrap` 仅 `16.93ms`；`Ubuntu` 26.04 关闭 `appendWindowsPath` 后，`/mnt/` PATH 条目由 `35 → 0`、缺失命令查找由 `247.84ms → 6.67ms`（实测提速 **37.2×**）且跨 OS 串扰归零。Windows 原生沙箱混挂 `\\wsl.localhost` 亦引发沙箱失败（Codex `#35380`、DSH `#9651`）。 | 事实 + 本机同语料实测 + 多源报告 | **A**（微软文档）/ **C+**（本机三轨实测与沙箱故障） | WSL 3.0.5 / 内核 `6.18.58.1`（2026-12-07 本机实测） | Microsoft Learn `wsl/filesystems`；[`wsl2-foundation/README.md`](../docs/wsl2-foundation/README.md)；`codex#35380`；`dsh#9651` | `Local-Verified`（架构红线 + 双轨路由） / **L1 红线 / Stage B** |
| **EV-G09** | Win11 ReFS Dev Drive（Defender 异步性能模式）对小文件元数据/包管理收益明显，但计算密集型 MSVC 约 ~2%、顺序 I/O ~0%，对 WSL2 无效；禁 `/disallowAv`。 | 事实 + 单机实测 | **A**（安全边界）/ **C+**（社区基准） | Win11 `22621.2338+` / `24H2+` CoW（2026-12-07） | Microsoft Dev Drive 文档；R2 §8.1 复核 | `Minimal-Exp`（EXP-05）/ **全局 L2** |
| **EV-G10** | 并发修改同一仓库须用 `git worktree` 防 `index.lock` 冲突；`.git/objects`、`UV_CACHE_DIR`、`sccache/ccache` 支持并发共享；严禁共享 `.venv`、`CARGO_TARGET_DIR` 或跨 OS SQLite WAL。 | 事实 + 实测 | **A**（工具并发语义）/ **B**（冲突压测） | 2026-12-07 核验 | Git / uv / sccache 官方文档；R2 §4.2–4.3 | `Direct-Adopt`（多并发场景） / **全局 L3** |
| **EV-G11** | `.wslconfig` 调优须结合 WSL 版本、宿主内存压力与 systemd/Docker 负载：部分场景下 `autoMemoryReclaim=gradual` 触发响应锁死（`WSL#10675`），紧内存下页缓存颠簸（`WSL#40420` 亦包含启用 swap 情形）；微软默认 swap 随宿主内存动态配置，不硬设固定 `8–16GB` 为全员必做。 | 事实 + 工程报告 | **A**（官方配置语义）/ **C+**（故障报告） | WSL `2.x`（2026-12-07 复核修订） | Microsoft Learn `wsl-config`；`WSL#10675`；`WSL#40420` | 按负载条件调优 / **全局 L3** |
| **EV-G12** | 观测优先复用官方诊断文档、各 Harness 原生 OTel（Claude/Codex/WorkBuddy）、本地压缩日志（DSH `.jsonl.zstd`）与按需 OS 工具（Windows ETW / Linux `pidstat`/`strace`）。 | 事实 + 工程设计 | **A**（原生能力）/ 工程设计 | 2026-12-07 核验 | Microsoft PowerShell Docs；各家 OTel 文档 | 按需启用 / **全局 L3** |

---

## 二、工具链、指令文件与 Token 经济学层（Tooling, Instructions & Economics）

| ID | 核心主张 | 主张类型 | 证据等级 | 观察版本窗口 / 核验日 | 关键一手来源（去重） | 处理分类与归属层级 |
|---|---|---|---:|---|---|---|
| **EV-T01** | Prompt Cache 读写主导真实 API 账单（~80% 真实总账单 / ~87% 重构成本）；中途切模型、开关 `/fast` 或热插拔 MCP 会击穿缓存；失败回溯优先 `/rewind` 而非 `/compact`。 | 实测 + 事实 | **B**（多研究一致）/ **A**（官方缓存机制） | 2026-07 ~ 2026-12 | PointFive `arXiv:2607.12161`；HarnessTax `arXiv:2612.05657`；OpenAI/Anthropic 缓存文档 | `Direct-Adopt` / **全局 L1** |
| **EV-T02** | 第三方有损 CLI 输出压缩代理（RTK / RTK-ML / Headroom / Caveman）诱发重查轮次，实测净账单持平或反涨 `+6.8%` 至 `+48.4%`（`r = 0.15`）。 | 实测 | **B** | 2026 下半年 | JetBrains SkillsBench（425 配对）；PointFive `arXiv:2607.12161` | `Reject-P3` / **P3 排雷** |
| **EV-T03** | 过早调低自动压缩阈值（Claude Code `64.8K`）在 Opus 5.5 15 题消融中致成功率显著跌 24.4 pp、耗时 1.56×。 | 实测 | **B**（注意单基准统计功效边界） | Claude Code `2.1.280`（2026-12） | HarnessTax `arXiv:2612.05657` | `Reject-P3` / **P3 排雷** |
| **EV-T04** | 无约束子 Agent 派生在 Codex TB2 增本 3.0×（TB-Science 14.2×）且无成功率提升，且存在约束漏传；应限并发与按需使用（具体并发数如 `2` 属团队初值选择，非论文验证的最优常数）。 | 实测 + 团队选择 | **B**（成本风险）/ 团队选择（具体上限值） | 2026-12-03 | HarnessTax `arXiv:2612.05657` | `Direct-Adopt`（原则） / **全局 L1** |
| **EV-T05** | 冗长或 `/init` 自动生成的指令文件因诱导额外校验反增 20%–23% 成本；精简聚焦确切命令与非默认约定的 `AGENTS.md` 可缩中位耗时 28.64%；顶部“代码优先于文档”可大幅抑制过时文档毒化（仓库 `<100 行` 与用户级“12 行”为维护约束/实用示例，非普适最优字数证明）。 | 实测 + 工程选择 | **B**（方向与机制）/ 工程选择（具体行数） | 2025-07 ~ 2026-10 | `arXiv:2602.11988v3`；`arXiv:2601.20404`；`arXiv:2610.30571`；`arXiv:2507.11538` | `Direct-Adopt` / **全局 L1** |
| **EV-T06** | 六端对 `AGENTS.md` 的发现机制存在覆盖/双重加载陷阱（Claude 遇 `CLAUDE.md` 忽略 `AGENTS.md`、Antigravity 双载 `AGENTS.md`+`GEMINI.md`、ZCode 不扫子目录不展开 `@import`、WorkBuddy 遇 `CODEBUDDY.md` 跳过 `AGENTS.md`）。 | 事实 | **A** | 2026-12-07 核验 | 六家官方文档（R2 §3.3、R3 §4.3） | `Direct-Adopt` / **全局 L1** |
| **EV-T07** | 高扇出批量任务（>5–10 文件）优先单次 `python -X utf8` 脚本或旗舰模型原生 PTC/Code Mode/REPL；单步查询强用 PTC 可贵 12.4×、准确率跌至 60%；弱模型易出脚本错误。 | 实测 | **B**（BFCL v4）/ **C+**（DSH `#475` / 生产日志） | 2026-08 ~ 2026-12 | `arXiv:2608.06370`；TDS 基准；DSH `#475` | `Direct-Adopt`（红线）+ `Minimal-Exp`（EXP-04） / **L1 原则 / L2 启用** |
| **EV-T08** | 未延迟加载的 30+ 工具重型图谱 MCP（如 36 工具 Serena）占 11.4K+ 首轮前缀且实测调用增 42%；优先内置工具 + 低 Schema 原生 LSP + MCP 延迟加载。 | 实测 | **B- / C+** | 2026 下半年 | Marmelab / Repowise / Zenn 实测；Purdue 基准 | `Reject-P3`（重型 MCP）+ `Minimal-Exp`（EXP-05 LSP） |
| **EV-T09** | Harness 原生输出截断优于第三方改写，但属原地有损截断，阈值过小可能漏关键报错（Codex `0.174.0` 模型目录可见 `10000` 条目）。 | 实测 + 事实 | **B**（HarnessTax）/ **A**（配置与模型目录）/ **C**（截断反馈） | Codex `0.174.0`（2026-12-07） | HarnessTax；`openai/codex` `models.json`、`#14206`/`#16664` | `Minimal-Exp`（EXP-02） / **L2 可选** |
| **EV-T10** | 手工沉淀的按需 Behavioral Skills 可降任务成本 7.88%–41.73%；安全红线须下沉为确定性 Hooks / OS 沙箱规则（Fail-Closed）。 | 实测 + 事实 | **B**（预印本）/ **A**（Hooks 机制） | 2026-09 ~ 2026-12 | Purdue `arXiv:2609.30725`；各家 Hooks 文档 | 按需沉淀 / **全局 L3** |

---

## 三、PowerShell 7.6 LTS vs 7.7 STS 专项层（Open Research Track）

| ID | 核心主张 | 主张类型 | 证据等级 | 观察版本窗口 / 核验日 | 关键一手来源（去重） | 处理分类与归属层级 |
|---|---|---|---:|---|---|---|
| **EV-PS01** | PowerShell 7.6 为 LTS（支持至 2028-11），`7.6.10`（2026-11-10）修补 `CVE-2026-121675`（`<7.6.10` 受影响）；`7.7.0`（2026-11-10 GA）基于 .NET 11（STS），且官方 Windows 发布包自 `7.7.0` 起不再提供 MSI（官方包形态为 MSIX/Store 与 ZIP，另有 `dotnet tool` 等其他安装渠道）。 | 事实 | **A** | `7.6.10` / `7.7.0`（2026-12-07 核验） | Microsoft Lifecycle；PowerShell Releases；`CVE-2026-121675`；Install PS on Windows Docs | `Direct-Adopt`（作为事实基准） / **专项基线事实** |
| **EV-PS02** | 截至 `2026-12-07` 的公开文献与上游 Issue 检索范围内，未发现可信的 `7.6.10` vs `7.7.0` AI Harness 端到端性能/失败率 A/B 证据；7.7 发布说明含启动/文件系统修复，亦含部分 breaking changes。 | 检索边界 + 官方事实 | **A**（7.7 发布说明）/ **检索未见证据（截至 2026-12-07）** | `7.7.0`（2026-12-07 检索截止） | PowerShell 7.7 GA Blog & What's New；R4 检索记录 | `Open-Research` / **待研究事项** |
| **EV-PS03** | `WindowsApps\pwsh.exe` 与跨用户沙箱存在真实 ACL 冲突，系统级 MSI 路径可闭环消除：**本机闭环实测（2026-12-07，Win11 `26100.4652` + Codex `0.174.0-alpha.17` `elevated` 沙箱）**：① 切换前 `pwsh 7.7.0` MSIX 别名与 `WindowsApps` 包内路径均报 **`CreateProcessAsUserW failed: 5 (拒绝访问)`**（非沙箱 8/8 通过，中位 1,043.7/1,109.6ms）；② 切换至官方 **`7.6.10` LTS MSI**（`C:\Program Files\PowerShell\7\pwsh.exe`，ACL 含 `BUILTIN\Users` & `ALL APPLICATION PACKAGES: ReadAndExecute`）后，全路径、裸 `pwsh.exe` PATH 与沙箱内 UTF-8 中文读取 **5/5 全部 ExitCode `0`**（同时观察到沙箱内 PS 运行于 `ConstrainedLanguage` 模式，并命中 DSH 第一优先路径）；③ 如实记录 `7.6.10 MSI (.NET 10.0.15)` 冷启中位 `1,240.0ms`（未快于 `7.7.0 MSIX`），推荐基线基于兼容性与 LTS 安全水位而非冷启速度。 | 本机闭环实测 + 本地源码 + 上游报告 | **A**（本地 DSH 源码 & ACL）/ **C+**（本机 Codex `elevated` 闭环复测 & `#26803`/`#18937`/`#32060`） | Win11 `26100.4652` / Codex `0.174.0-alpha.17` / PS `7.6.10` MSI / DSH `0.2.2-rc.1`（2026-12-07） | [`PHASE3A_EMPIRICAL_REPORT.md`](../docs/PHASE3A_EMPIRICAL_REPORT.md)；DSH `dsh-pwsh-local/lib/index.js`；`openai/codex#26803`/`#18937`/`#32060` | `Local-Verified`（`7.6.10 MSI` 团队基线）+ `Open-Research`（纯 7.6 vs 7.7 运行时） |
| **EV-PS04** | 启动耗时受二进制发布形态与 Profile/PSReadLine 影响显著：`PowerShell#27837` 测得 7.6.4 framework-dependent 慢于 self-contained（~418ms vs ~190ms）；微软官方建议非交互场景隔离 Profile 与 PSReadLine。 | 事实 + 工程报告 | **A**（微软排查指南）/ **C**（`#27837`） | PS `7.6.4`（2026-12-07） | Microsoft `startup-performance.md`；`PowerShell#27837` | `Local-Check`（B1 静态查）+ `Open-Research` |
| **EV-PS05** | 验证设计规范：禁止将“7.6 vs 7.7 发行运行时组合（含 .NET 10/11）”与“MSI/MSIX/ZIP 安装封装”混为单一变量测试；两类对照必须分别实施。 | 工程设计 | **工程设计决定**（基于 `EV-PS01` 事实） | 2026-12-07 确立 | 本项目 [`ADR-003`](../docs/decisions/ADR-003-powershell-7.6-vs-7.7-open-investigation.md) & R4 方法建议 | `Direct-Adopt`（实验规范） / **EXP-01 协议** |

---

## 四、六款 Harness 专项层（Per-Harness Evidence）

| ID | Harness | 核心主张（区分事实 / 实测 / 选择） | 主张类型 | 证据等级 | 观察版本窗口 / 核验日 | 关键一手来源 | 处理分类与归属层级 |
|---|---|---|---|---|---:|---|---|
| **EV-H01** | **Claude Code** | Windows PowerShell 工具双进程启动（AST 解析 + 执行），实测会话中位 1,345 ms；官方提供 `CLAUDE_CODE_USE_POWERSHELL_TOOL=0` 关闭该工具（实施前须确认 Git Bash 可用与工具链依赖）。 | 事实 + 实测 | **A**（变量与双工具行为）/ **C+**（耗时样本） | 2026 稳定线（2026-12-07） | `claude-code#101009`、`#83928` | `Local-Check` → 条件 `Direct-Adopt` / **L1** |
| **EV-H02** | **Claude Code** | Windows Git Bash 登录态默认加载大量 `__git_*` 补全函数（`#81519` 原测于 CLI `2.1.220`）；**本机纯 Git Bash 实测（2026-12-07，未启 `claude`）**：`D:\Git\bin\bash.exe -lc` 加载 **145 个函数（含 83 个 `__git*`）**、中位冷启 **1,069 ms**（非登录 `-c` 仅 179 ms）；加入 4 行 `~/.bashrc` 守卫后非交互登录降至 **0 个 `__git*`**，交互态完整保留 83 个（Claude 进程保持 `not_tested`）。 | 本机实测 + 上游报告 | **C+** | Git `2.55.0.windows.2`（2026-12-07 本机复现）；Claude `2.1.327` 未启 | `claude-code#81519`；[`PHASE3A_EMPIRICAL_REPORT.md`](../docs/PHASE3A_EMPIRICAL_REPORT.md) | `Local-Verified`（Git Bash 根因与守卫） / **L1** |
| **EV-H03** | **Claude Code** | 原生 Windows 无内置 Bash OS 沙箱；WSL2 支持 `bubblewrap + socat` 且沙箱仅包 Shell 不包内置文件工具；长开机 MSYS2 Desktop Heap 退化（`#80670`）；`idleCompaction` 需 `v2.1.290+` 独立评估。 | 事实 + 工程报告 | **A**（沙箱边界与参数）/ **C+**（`#80670`） | CLI `v2.1.290–2.1.337`（2026-12-07） | Claude Sandboxing 官方文档；`#80670` | `Direct-Adopt`（认知） / **L1 / L3** |
| **EV-H04** | **Codex** | Desktop WSL 模式跨 `/mnt/c` 扫 `.tmp/plugins` 致 91–177s 卡顿（`#26149`/`#26766`）；Windows 原生项目混挂 `\\wsl.localhost` 破坏沙箱（`#35380`）。 | 工程报告 | **C+** | Desktop `26.601–26.1013` / CLI `0.137–0.139` | `codex#26149`/`#26766`/`#26985`/`#35380` | `Direct-Adopt`（禁混挂） / **L1 / L3** |
| **EV-H05** | **Codex** | ① `rust-v0.174.0` 中 `unified_exec` 与 `code_mode_host` 默认启用、独立 `code_mode` 默认关，`unified_exec` 已处理 Win 沙箱与 MXC 分支；② `allow_login_shell`、`features.prefer_mxc`（独立 CLI 默认关、消费 Desktop 可自动偏好；显式 `mxc` 不可用会失败不回退）、`default_permissions`（不可与旧沙箱叠加）、`agents.max_concurrent_threads_per_session`（算派生线程不含主线程）、MCP `startup_timeout_sec`（默认 10s）均属官方配置事实；③ `approval_policy = "untrusted"` 不被当前参考直接支持，`[profiles]` 仅处于考虑弃用阶段（`#14456`）；④ 并发上限取 `2` 与关 `allow_login_shell` 属**团队选择**（须评估登录环境依赖）。 | 事实 + 团队选择 | **A**（源码与官方配置参考）/ 团队选择（取值） | CLI `rust-v0.174.0` / Desktop `26.1120`（2026-12-07 复核） | Codex 源码 `features/src/lib.rs`、`unified_exec.rs`；官方 Config Reference / Windows Sandbox / Permissions 文档；`#14456` | `Local-Check` → 条件落地 / **L1 / L2** |
| **EV-H06** | **Codex** | 捆绑精简 Git 缺 `bash.exe` 致 Bash 调用静默落回 `cmd.exe`（`#62995`/`#40328`），且 Desktop 忽略 `shell_environment_policy.set.PATH`（`#64717`）。 | 工程报告 | **C+** | Desktop `26.x`（2026-12） | `codex#62995`/`#40328`/`#64717` | `Local-Check` → 条件启用 / **L2** |
| **EV-H07** | **Antigravity** | 单机 324 会话审计：`run_command` 冷启临时 PS ~1.2s + 同步安全审查 0.9–5.1s（`read_file` 4ms），`git grep` exit 1 致 154 次误判，压缩丢路径致 1,693 次重读。 | 单机大样本实测 | **B-** | Antigravity `2.4+` 审计（2026-12） | Google AI Forum `#207027`/`#206971` | `Direct-Adopt`（工具与压缩卫生） / **L1** |
| **EV-H08** | **Antigravity** | Win11 24H2（2026-08+ 更新）支持 AppContainer 沙箱；Google 文档支持 Windows 整行 `regex:` 权限拒绝规则（示例规则仅覆盖匹配命令，须保留沙箱与审批）；严禁开 Turbo（`#185012`）；Win 下切 Git Bash 易假死（`#123426`）；`datacloud_telemetry` 故障应急法（`#180830`）。 | 事实 + 工程报告 | **A**（沙箱与权限文档）/ **C+**（社区故障） | App `v2.26–2.33+` / CLI `v1.4.4–1.5.14+`（2026-12-07） | Google Antigravity Permissions & Sandbox 文档；Forum `#185012`/`#123426`/`#180830`/`#196871` | `Local-Check` → `Direct-Adopt` / **L1 / L3** |
| **EV-H09** | **DSH** | 持久化 `pwsh`（`minimal`）存在沙箱失败（`#15038`）、缺 `-NonInteractive` 触发 PSReadLine 提示（`#14642`，非 7.7 独有）与吞报错（`#13735`）；`0xC0000142` 系 DLL 初始化失败结果码（见 `#10066`/`#12144`/`#9687`/`#8991`/`#12783`），跨 PS 5.1/7.6.6 复现，不可借降级 PS 解决，但单次退出码亦不足以单独定性 GPO/CNG，须结合宿主/预设/沙箱与日志排查。 | 工程报告 | **C+** | DSH `0.2.2-rc.5`（预览版，2026-12-07） | `dsh#15038`/`#14642`/`#13735`/`#10066`/`#12144`/`#9687`/`#8991`/`#12783` | `Local-Check`（B1 静态 + B2 隔离探测）→ 条件路由 / **L1** |
| **EV-H10** | **DSH** | 大仓中 `dsh-workspace-changes` 每轮同步写临时索引/树对象导致首步阻塞（`#13245`）；长会话二次方膨胀（`#8403`）；需核查 `compaction-basic` 与 `tool-result-pruner` 启用（`#2367`）；2026-11-01 起 Search/Fetch API 按 `$0.75/1K` 次计费。 | 事实 + 工程报告 | **A**（计费公告与配置键）/ **C+**（阻塞与膨胀实测） | DSH `0.1.0-rc.6` ~ `0.2.2-rc.5` | `dsh#13245`/`#8403`/`#2367`；官方定价说明 | `Local-Check`（B2 `--dump-config`）→ `Direct-Adopt` / **L1 / L2** |
| **EV-H11** | **ZCode** | GUI 原生支持 `集成终端Shell`（`#224`）；`#466` 在 **Win10 + ZCode `3.10.2` + Git Bash** 下因中文路径报 Exit 127 并以切 CMD 临时绕过（**仅作排障线索，不作为 `3.18.2+` 必然失败结论**）；500K 上下文与关闭“工作区记忆”属用户偏好，独立评估；`v3.18.2+` 修复部分登录缺陷。 | 事实 + 个案报告 + 偏好选择 | **A**（官方功能与说明）/ **C**（`#466` 个案）/ 偏好选择 | Desktop `3.10.2`（`#466`）~ `v3.18.2`（2026-12-07） | ZCode 官方文档；`zai-org/feedback#224`/`#335`/`#466` | `Local-Check` → 症状触发时实施 / **L1 / L2** |
| **EV-H12** | **ZCode** | 退出桌面端后 WSL 守护进程滞留 1.55–1.81 GB 内存（`#1303`，`R3-ISSUE-026`），可用 `zcode stop --json` 回收；无头 CLI ~2 小时凭据过期（`#1371`）；定时/闲时任务仅限本地项目。 | 事实 + 工程报告 | **A**（产品限制）/ **C+**（`#1303`/`#1371`） | Desktop `v3.16–3.18.2` | `zai-org/feedback#1303`/`#1371`；官方文档 | `Local-Check`（仅 WSL 远程用户） / **L2 / L3** |
| **EV-H13** | **WorkBuddy** | ① 桌面端 `v5.11.4+` 修复注册表阻塞、进程残留与 CE MCP 丢失，提供“智能体团队管理”开关与任务保留期选项（**注意：60/90 天保留期仅对新建任务生效且期满清理未保存对话，拨回开关不可恢复，属不可逆留存决策，移出 L1 归入 L2 自选**）；② CLI 提供 `CODEBUDDY_CONFIG_DIR`、`CODEBUDDY_DISABLE_PARENT_MEMORY`、`CODEBUDDY_BASH_ASSISTANT_BUDGET_MS`，且 Windows Hooks/Worktree 强依赖 Git Bash（参数存在为 A 级，实际效率收益待核查）。 | 事实 + 留存决策 | **A**（官方 Changelog 与参数文档）/ 留存选择（60/90 天） | 桌面端 `v5.11.4` / CLI `v2.186.0`（2026-12-07） | WorkBuddy System Settings、Changelog & CLI 文档 | `Local-Check` → 条件落地（保留期移 L2） / **L1 / L2** |
| **EV-H14** | **WorkBuddy** | CLI `CODEBUDDY_USE_POWERSHELL_TOOL=0`（只留 Git Bash vs 双 Shell）与 `REPL`/`ptc` 模式在真实工作流中的净收益尚缺独立第三方对照；桌面端底层 Shell 与 WSL 开关未公开。 | 事实（能力存在）/ 证据缺口 | **A**（选项存在）/ **无第三方对照** | CLI `v2.138–2.186`（2026-12-07） | WorkBuddy CLI 工具参考 | `Minimal-Exp`（EXP-03/04）+ 持续追踪 / **L2** |
