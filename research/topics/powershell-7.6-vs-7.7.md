# 专项待研究事项：PowerShell 7.6 LTS 与 7.7 STS 版本、安装方式及 Harness 兼容性

- **状态**：`Team Baseline Verified (7.6.10 LTS MSI); Pure Engine Comparison Open`
- **关联决策**：[`ADR-003`](../../docs/decisions/ADR-003-powershell-7.6-vs-7.7-open-investigation.md)
- **证据来源**：R3（§1.2、§2、§5.1）与 R4（全文）存在关键归因分歧（见 [`INDEX.md`](../INDEX.md) 冲突 **C-02**），已结合本机 Phase 3A/3B 实证收口团队兼容基线

> **核心研究立场**：本项目已通过本机实证确认 **`PowerShell 7.6.10 LTS (MSI)`** 为 EarthSeek 团队当前最具兼容确定性的基线（解决 Codex `elevated` 跨用户沙箱对每用户 MSIX 的 Error 5 拒绝访问），但**严格遵守不混淆变量铁律**：仍**不宣称“7.6 引擎比 7.7 更快”**（实测 `7.6.10 MSI / .NET 10` 单次冷启反高约 130–196 ms），并将 7.6 vs 7.7 纯运行时对照保持开放状态。

---

## 1. 已经核实的 A 级官方事实（截至 2026-12-07）

1. **分支与生命周期**：
   - **PowerShell 7.6** 为 **LTS** 分支，官方支持至 **2028 年 11 月**。
   - **PowerShell 7.7** 为 **STS** 分支（基于 .NET 11），于 **2026 年 11 月 10 日** GA。
2. **安全补丁水位（重要）**：
   - 7.6 分支最新补丁已至 **7.6.10**（2026-11-10 发布）；低于 7.6.10 的版本（如前序报告或上游基准中的 `7.6.2`、`7.6.4`、`7.6.6`）均受 **`CVE-2026-121675`** 影响，而 `7.7.0` 已包含该修复。
3. **官方 Windows 安装包形态变化（明确区分官方发布包与其他渠道）**：
   - 自 PowerShell 7.6 起，`winget` 默认安装 **MSIX** 包；
   - **自 PowerShell 7.7.0 起，微软不再提供 Windows MSI（WiX）安装包**，官方 Windows 发布包形态为 **MSIX / Microsoft Store** 与 **ZIP**（ZIP 被微软文档推荐用于 side-by-side 与多版本并存）；
   - 此外，Windows 环境下还存在其他安装渠道（如 `.NET Global Tool` / `dotnet tool` 等），与上述官方独立发布包属于不同分发形态，清点时应单独区分。
4. **7.7 引擎定位与破坏性变更**：
   - 7.7 官方发布说明包含若干 startup、文件系统与 tab completion 改进，无官方依据称其引擎退化；但包含部分 cmdlet 行为变化与 breaking changes（例如 `New-Guid` 默认行为变更等），升级需关注既有脚本兼容性。

---

## 2. 已经可以排除的错误归因（避免误判）

| 历史故障引用 | 曾被误读的方向 | 实际核实的机制根因与证据边界 | 证据等级 |
|---|---|---|---|
| `deepseek-harness#14642`（DSH 0.2.2-rc.5 + PS 7.7.0 持久化 pwsh 挂死 300s） | 归因为 PS 7.7 回归 | DSH persistent PTY 启动参数 `['-NoLogo', '-NoProfile']` 缺 `-NonInteractive`，触发 PSReadLine 签名信任交互提示；同机制早在 PS **7.4.4**（`PowerShell#24122`）已出现。 | **C+** |
| `deepseek-harness#12783` & `#8991`（PS 7.6.6 / 5.1 报 `0xC0000142`） | 归因为 PS 版本缺陷 | `0xC0000142` 系 DLL 初始化失败，在 PS 5.1 与 7.6.6 均复现，根因指向 DSH Windows ACL 沙箱与宿主/环境组合，**降级 PowerShell 无效**。 | **C+** |
| `openai/codex#26803`（`CreateProcessAsUserW failed: 5`） | 泛化为“MSIX 必然失败” | 单机复现显示 Codex `0.148.0` 对 MSIX 与 MSI 绝对路径均成功（注：报告者未在 `0.146/0.147` 重测 MSI，强归因限于该版本窗口）。 | **C+** |
| `openai/codex#18937` & `#32060`（`WindowsApps\pwsh.exe` alias 失败 / 1312） | 泛化为“7.7/MSIX 全版本必崩” | 核心指向 **`%LOCALAPPDATA%\Microsoft\WindowsApps\pwsh.exe` App Execution Alias 与 Harness PATH-first discovery + 沙箱跨用户 spawn 组合**，非语言引擎本身问题。 | **C+** |
| `PowerShell#27837`（7.6.4 启动耗时差异） | 误解为大版本快慢 | 测得 framework-dependent 构建启动约 418 ms vs self-contained 约 190 ms，说明**二进制构建/封装形态**对冷启的影响可能大于 7.6/7.7 大版本号。 | **C** |

---

## 3. 核心未决研究问题（Open Questions）

1. **Q1（安装封装 × 沙箱兼容性）**：在当前最新六款 Harness（尤其是 Codex MXC、Antigravity AppContainer、DSH Windows ACL、WorkBuddy sandbox-cli）下，**MSI（仅 7.6.x）**、**MSIX（分列 `WindowsApps` alias 与包内绝对路径）** 与 **side-by-side ZIP（self-contained）** 各自是否触发启动失败、权限拒绝或额外延迟？
2. **Q2（7.6.10 vs 7.7.0 发行运行时组合差异）**：在同架构、均为 self-contained ZIP、绝对路径、相同 `-NoLogo -NoProfile -NonInteractive` 与同一 Harness/沙箱条件下，7.6.10（.NET 10）与 7.7.0（.NET 11）两个**发行运行时组合**的冷启耗时、命令成功率与 breaking changes 影响是否存在可观测差异？
3. **Q3（团队标准化部署策略）**：在 7.7 已取消 MSI 的趋势下，EarthSeek 多成员 Windows 工作站应如何定义 L1/L2 基线（7.6.10+ LTS 兼容基线 / 原生 MSIX / 受控 ZIP）？
4. **Q4（各 Harness 实际 Shell Discovery）**：六款 Harness 在本机当前版本中分别解析哪个二进制（或是否回落 Windows PowerShell 5.1），以及是否传入 `-NoProfile` / `-NonInteractive`？

---

## 4. 严格的实验隔离原则（对应 `VALIDATION_PLAN.md` EXP-01）

1. **禁止混淆变量**：严禁拿“7.6.10 MSI”对比“7.7.0 MSIX”并宣称测出“7.6 vs 7.7 差异”。
2. **拆分为两组独立最小测试**（仅在公开无答案且会改变团队推荐时才执行）：
   - **发行运行时组合组**：同架构 `7.6.10` vs `7.7.0` **self-contained ZIP** 绝对路径 + 相同参数与沙箱（明确注明 `.NET 10` / `.NET 11` 随版本同步变动，比较的是两个发行运行时组合）。
   - **安装封装组**：在同一 `7.6.x` 补丁内比 **MSI / MSIX（alias 与包内实际路径分列）/ ZIP**；在同一 `7.7.x` 补丁内比 **MSIX（alias 与包内实际路径分列）/ ZIP**（`7.7` 的 MSI 标为 `不提供`）。

---

## 5. 分阶段体检字段（严格区分被动清点与主动探测）

### Phase 1 被动只读清点结果（2026-12-07 本机实测，零执行 Profile、零写入）
- **候选路径与安装封装**（[`docs/BASELINE_SNAPSHOT.md`](../../docs/BASELINE_SNAPSHOT.md)）：
  - `%LOCALAPPDATA%\Microsoft\WindowsApps\pwsh.exe`（0 字节 `AppExecLink` 重解析点，`pkg_form = msix_app_exec_alias`）→ 对应 Appx 包 `Microsoft.PowerShell` **`7.7.0.0`（X64 MSIX）**；
  - `C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe`（内置 5.1，`PE 10.0.26100.1`）；
  - `C:\Program Files\PowerShell\7\pwsh.exe`：**不存在**；MSI/WiX 卸载项：**无**；`%USERPROFILE%\.dotnet\tools\pwsh.exe`：**不存在**。
- **当前执行进程 `$PSVersionTable`**：`5.1.26100.4652`（`Desktop`，仅代表当前清点所处进程，不外推其他候选或六款 Harness）。
- **ExecutionPolicy 与 Profiles**：`CurrentUser = RemoteSigned`；全部 5 处 Profile 路径（含 `Documents\PowerShell\Microsoft.PowerShell_profile.ps1`）均**不存在**（零用户 Profile 启动负担）。
- **阶段研判（仍保持严格中立）**：本机当前仅部署 **PowerShell `7.7.0.0` MSIX**（不涉及 `<7.6.10` 的 `CVE-2026-121675` 漏洞）。不据此预设降级或卸载 MSIX，待 Phase 1.5/3 结合本机 Codex (`26.1201.5006.0`)、Antigravity (`2.35.1`) 与 DSH 的真实运行表现再决定是否需要触发 EXP-01 隔离验证。

### Phase 3A 本机零 API 实证结果（2026-12-07，[`docs/PHASE3A_EMPIRICAL_REPORT.md`](../../docs/PHASE3A_EMPIRICAL_REPORT.md)）
1. **非沙箱冷启与 UTF-8 实测（8 轮正反交替，全部 8/8 通过）**：
   - `cmd.exe` **60.5 ms**、Git Bash 非登录 **179.2 ms**、PS 5.1 **643.0 ms**、**`pwsh 7.7.0` MSIX alias 1,043.7 ms**（默认参数 1,059.2 ms；包内直连 1,109.6 ms）、Git Bash 登录态 **1,069.0 ms**。
   - UTF-8 中文文本默认 `Get-Content -Raw` 读取：PS 5.1 返回 **`False`**（`gb2312` 静默乱码），PS `7.7.0` 返回 **`True`**（但重定向输出代码页仍为 `gb2312`）。
2. **Codex `0.174.0-alpha.17` `elevated` 沙箱四组实测（Win11 `26100.4652`，零 API 消耗）**：
   - `cmd.exe`（ExitCode `0`）与系统 PS 5.1（ExitCode `0`）**通过**；
   - **`%LOCALAPPDATA%\Microsoft\WindowsApps\pwsh.exe` 别名**与 **`C:\Program Files\WindowsApps\Microsoft.PowerShell_7.7.0.0_...\pwsh.exe` 包内绝对路径**双双失败：**`CreateProcessAsUserW failed: 5 (拒绝访问。)`**。
3. **DSH `0.2.2-rc.1` 源码核实（`dsh-pwsh-local/lib/index.js`）**：显式用 `lstatSync` 兼容 Store/MSIX alias，默认传 `-NoLogo -NoProfile -NonInteractive` + UTF-8 `ENCODING_PREAMBLE`，并支持 `pwshPath` 显式路径覆盖。
4. **阶段性科学结论（严格区分变量，仍不预设 7.6 vs 7.7 引擎优劣）**：
   - **已证实**：在本机 `Win11 26100.4652` + **Codex `elevated` 跨用户沙箱**组合下，**每用户 MSIX 封装（包括别名与 `WindowsApps` 包内路径）因 ACL 拒绝访问而 100% 失败（Error 5）**；这属于**封装形态 × 跨用户沙箱 ACL 冲突**，并非 PowerShell `7.7` 引擎缺陷。

### Phase 3B 本机切换 `PowerShell 7.6.10 LTS (MSI)` 闭环复测结果（2026-12-07，[`docs/PHASE3A_EMPIRICAL_REPORT.md`](../../docs/PHASE3A_EMPIRICAL_REPORT.md) §四）
1. **Codex `0.174.0-alpha.17` `elevated` 沙箱 5/5 全部通过（`Error 5` 彻底清零）**：
   - 经用户批准安装官方 `PowerShell-7.6.10-win-x64.msi`（SHA-256 精确校验，ACL 含 `BUILTIN\Users` & `ALL APPLICATION PACKAGES: ReadAndExecute`）并卸载旧版 `7.7.0.0` MSIX 后：
     - `C:\Program Files\PowerShell\7\pwsh.exe` 绝对路径调用：ExitCode **`0`**（输出 `7.6.10`、`ConstrainedLanguage`）；
     - 裸 `pwsh.exe`（经系统 PATH）调用：ExitCode **`0`**；
     - 沙箱内 `pwsh.exe` 默认 `Get-Content -Raw` 读 UTF-8 中文文件：ExitCode **`0`**（`True`，长度 `17` 无损）；
   - 同时 `C:\Program Files\PowerShell\7\pwsh.exe` 存在后直接命中 DSH `dsh-pwsh-local` 第一优先查找路径。
2. **部署形态前后冷启实测（严守 `ADR-003` 反混淆声明）**：
   - 8 轮交替实测 `7.6.10 MSI`（`.NET 10.0.15`）冷启中位 **`1,240.0 ms`**（默认参数 `1,241.5 ms`），对照组 `cmd` `38.1 ms`、`PS 5.1` `556.6 ms`、Git Bash `-c` `185.9 ms`；
   - 相较 Phase 3A 的 `7.7.0 MSIX`（`.NET 11.0.0`，中位 `1,043.7–1,109.6 ms`），`7.6.10 MSI` 冷启**未更快**（高约 130–196 ms，叠加了 .NET 10/11、MSI/MSIX 封装与新装二进制初次扫描等多重变量）。
   - 该结果直接印证了“**推荐 7.6.10 LTS MSI 是为了确定性沙箱兼容 + LTS 安全水位，绝不是为了冷启提速**”的科学严谨口径；纯 7.6 vs 7.7 运行时对比留待未来按需用双 self-contained ZIP 隔离测试。
