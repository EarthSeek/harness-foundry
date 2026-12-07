# Phase 3A / 3B 本机零 API 成本实证验证报告（Shell / 检索 / EXP-01 兼容性闭环）

- **测试日期**：2026-12-07
- **测试环境（已脱敏）**：Windows 11 24H2 Build `26100.4652`（最新补丁 2025-07）、内置 Windows PowerShell `5.1.26100.4652`、Git `2.55.0.windows.2`（`D:\Git\bin\bash.exe`）、`rg 16.0.0`、`fd 10.5.2`、`uv 0.13.13`、Codex Desktop `26.1201.5006.0`（内置 `codex-cli 0.174.0-alpha.17`）、DSH `0.2.2-rc.1`。
  - **Phase 3A 基线**：PowerShell `7.7.0` MSIX（`.NET 11.0.0`）；
  - **Phase 3B 切换后复测**：经用户明确批准安装官方 `PowerShell-7.6.10-win-x64.msi`（`.NET 10.0.15`，`C:\Program Files\PowerShell\7\pwsh.exe`）并卸载旧版 `7.7.0.0` MSIX。
- **执行边界声明**：全程**零模型 API 调用、零 Claude Code 进程启动、零系统更新**；原始结果 JSON 存于 `.gitignore` 忽略的 `local-snapshots/`（`2026-12-07_phase3a-*.json` 与 `2026-12-07_phase3b-ps7610-msi.json`）。

---

## 一、Shell 冷启延迟矩阵与 UTF-8 编码实证（8 轮正反交替，1 轮预热）

在同一工作站与默认系统安全策略下，对 7 组非交互/登录 Shell 入口进行 8 轮正反交替测量（消除顺序漂移）：

| 测试目标 | 成功次数 | 最小 (ms) | **中位数 (ms)** | 均值 (ms) | P95 (ms) | 相对 `cmd` 倍率 |
|---|---:|---:|---:|---:|---:|---:|
| `cmd.exe /d /c echo OK`（基线） | 8/8 | 59.3 | **60.5** | 62.1 | 70.7 | 1.0× |
| `D:\Git\bin\bash.exe -c "echo OK"`（非登录） | 8/8 | 172.0 | **179.2** | 178.8 | 185.9 | 3.0× |
| `powershell.exe` 5.1（`-NoLogo -NoProfile -NonInteractive`） | 8/8 | 623.3 | **643.0** | 653.9 | 712.8 | 10.6× |
| **`pwsh.exe` 7.7.0 MSIX alias**（`-NoLogo -NoProfile -NonInteractive`） | 8/8 | 1,025.6 | **1,043.7** | 1,067.5 | 1,196.6 | 17.3× |
| `pwsh.exe` 7.7.0 MSIX alias（默认参数；本机 0 份 Profile） | 8/8 | 1,033.3 | **1,059.2** | 1,081.4 | 1,202.6 | 17.5× |
| `pwsh.exe` 7.7.0 MSIX 包内绝对路径（`-NoLogo -NoProfile -NonInteractive`） | 8/8 | 1,074.9 | **1,109.6** | 1,128.0 | 1,244.0 | 18.3× |
| `D:\Git\bin\bash.exe -lc "source ~/.bashrc; echo OK"`（登录态） | 8/8 | 1,040.2 | **1,069.0** | 1,070.1 | 1,111.7 | 17.7× |

### 核心实证结论
1. **单次 PowerShell 启动固定税显著**：本机单次 `pwsh 7.7.0` MSIX 冷启约 **1.04 s**，PS 5.1 约 **0.64 s**，非登录 Git Bash 仅 **0.18 s**。因此合并只读命令、优先内置文件工具与单次 `python -X utf8` 批处理在本机具有直接可观的端到端延迟收益。
2. **登录态 Git Bash 慢 6.0× 且复现 `#81519` 根因**：`D:\Git\bin\bash.exe -lc` 耗时 **1,069 ms**（对比 `-c` 的 179 ms），并实测默认加载 **145 个函数（含 143 个 `_*git*` 与 83 个双下划线 `__git*` 函数）**。写入 4 行 `~/.bashrc` 非交互清理守卫后，纯 Git Bash 实测非交互登录态降至 **2 个总函数 / `0` 个 `__git*`**，而交互式终端（`-lic`）完整保留全部 **83 个 `__git*`** 补全函数（全程未启动 Claude Code）。
3. **非沙箱环境下 MSIX 别名与包内路径均正常，延迟主要来自运行时/安全扫描而非 Profile**：本机无用户 Profile，`-NoLogo -NoProfile -NonInteractive` 与默认参数中位仅差 15.5 ms。
4. **PS 5.1 静默 UTF-8 乱码在本机直接复现**：对含中文及 Unicode 符号的 UTF-8 无 BOM 文本（`"中文测试_UTF8_Check_✓"`）：
   - Windows PowerShell 5.1 默认 `Get-Content -Raw` 比对返回 **`False`**（在系统 `gb2312` 代码页下静默损坏）；
   - PowerShell `7.7.0` 默认 `Get-Content -Raw` 比对返回 **`True`**（无损读取）；
   - 但 `pwsh 7.7.0` 在重定向管道下 `[Console]::OutputEncoding.WebName` 仍为 **`gb2312`**，印证了 DSH `ENCODING_PREAMBLE` 与全局 `PYTHONUTF8=1` 的必要性。

---

## 二、本机文件发现与文本检索对照实测（验证 `EV-G01` 与 `C-08` 口径）

- **测试目录**：只读目录 `D:\Git\usr\share`（精确包含 **4,051 个文件**，预热 1 轮后执行 5 轮配对测量）。

| 任务 | 现代 CLI 工具 | PowerShell 递归命令 | 输出一致性 | 实测中位加速比 | 实测 P95 加速比 |
|---|---|---|---|---:|---:|
| **文件发现**（4,051 文件） | `fd 10.5.2`：中位 **124.3 ms**（P95 154.8 ms） | `Get-ChildItem -Recurse`：中位 **1,049.4 ms**（P95 1,251.4 ms） | 精确一致（4,051 vs 4,051） | **8.4×** | **8.1×** |
| **全文检索**（匹配 `'copyright'`） | `rg 16.0.0`：中位 **479.3 ms**（P95 534.9 ms） | `Get-ChildItem \| Select-String -List`：中位 **6,581.1 ms**（均值 9,548.9 ms，P95 **21,924.3 ms**） | 高度一致（683 vs 684 文件，1 处二进制/编码边界差异） | **13.7×** | **41.0×** |

> **方法学印证**：本机热缓存实测再次验证了 `EV-G01` 将 `rg`/`fd` 纳入 L1 必做的充分理由，同时也用一手数据证明了 `C-08` / `ADR-004` **不将外部单机“1,215×–1,831×”极值写成团队通用承诺**的科学克制。

---

## 三、EXP-01 核心突破：Codex `elevated` 沙箱 × `pwsh 7.7.0` MSIX 与 DSH 源码实证

### 1. Codex `0.174.0-alpha.17` `elevated` 沙箱四组实测（隔离目录，零 API 消耗）

在隔离临时目录使用本机 Codex Desktop 内置 `codex.exe`（`0.174.0-alpha.17`）直接执行 `codex sandbox -- <cmd>`（受本机 Win11 `26100.4652` 限制，实际运行于当前 `windows.sandbox = "elevated"`）：

| 测试项 | 可执行文件路径形态 | 退出码 | 实测结果（注：单次 CLI 调用含沙箱初始化，耗时不代表会话内单步延迟） |
|---|---|---:|---|
| **`codex_elev_cmd`** | `cmd.exe`（系统目录） | **`0`** | **`CODEX_CMD_OK`（通过）** |
| **`codex_elev_ps51`** | `C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe` | **`0`** | **`CODEX_PS51_OK`（通过）** |
| **`codex_elev_pwsh_alias`** | `%LOCALAPPDATA%\Microsoft\WindowsApps\pwsh.exe`（7.7.0 MSIX alias） | **`1`** | **失败**：`CreateProcessAsUserW failed: 5 (拒绝访问。)` |
| **`codex_elev_pwsh_pkg`** | `C:\Program Files\WindowsApps\Microsoft.PowerShell_7.7.0.0_x64__8wekyb3d8bbwe\pwsh.exe` | **`1`** | **失败**：`CreateProcessAsUserW failed: 5 (拒绝访问。)` |

### 2. DSH `0.2.2-rc.1` 本地源码核实（`dsh-pwsh-local/lib/index.js`）
- 源码 `L23–65` 证实：DSH 解析顺序为 `C:\Program Files\PowerShell\7\pwsh.exe` → `env.PATH`（含 Store/MSIX 别名）→ 系统 PS 5.1，并**刻意使用 `lstatSync` 识别 Store App Execution Alias 以避免 `statSync` 触发 `WindowsApps` ACL 的 `EACCES`**；
- 源码 `L70` & `L100` 证实：一次性 `dsh-tool-pwsh` 默认传递 `-NoLogo -NoProfile -NonInteractive -Command` 并注入 UTF-8 `ENCODING_PREAMBLE`，且原生支持通过 `pwshPath` 配置项显式指定可执行路径。

### 3. 对 `EXP-01`（PowerShell 7.6 LTS vs 7.7 STS）的决定性启示
1. **精准剥离根因**：`pwsh 7.7.0` MSIX 在本机普通用户上下文下 8/8 通过，但在 **Codex `0.174.0-alpha.17` `elevated` 沙箱**下无论是 alias 还是包内绝对路径均报 Win32 Error 5（`拒绝访问`），而位于系统可读目录的 `cmd.exe` 与 PS 5.1 均通过。这证明本机故障根因是**每用户 MSIX 目录 ACL 与 Codex `elevated` 跨用户沙箱（`CreateProcessAsUserW`）权限隔离冲突**，**而非 PowerShell `7.7` 引擎本身故障**。
2. **无需降级 PowerShell 的候选解法**：在暂不升级 Win11 补丁（暂不用 MXC）的前提下，若希望 Codex `elevated` 沙箱能够无错运行 PowerShell 7（避免落回 PS 5.1 乱码），存在两条清晰且**不必降级至 7.6** 的验证路径：
   - **路径 A（不降级 7.7）**：将微软官方 **`PowerShell-7.7.0-win-x64.zip`（self-contained）** 解压至标准多用户可读目录（如 `D:\Tools\PowerShell-7.7.0\`）并纳入系统 PATH 置于 `WindowsApps` 之前（或在 Codex 沙箱下用 `codex sandbox` 直接验收）；
   - **路径 B（LTS MSI）**：使用仍在生命周期内的 **`7.6.10` LTS MSI**（安装至 `C:\Program Files\PowerShell\7\`，天然具备标准可读 ACL）。
3. **关于 `7.6.10` vs `7.7.0` 双 ZIP 纯运行时对比**：已探活官方 `PowerShell-7.6.10-win-x64.zip` 为 HTTP 200（`104.5 MB`），因 GitHub Releases 下载速率受限（约 210 MB 双包），留待团队确需在 `7.6.10` 与 `7.7.0` 之间评估纯运行时差异时再执行下载对照。

---

## 四、Phase 3B 闭环实证：切换 `PowerShell 7.6.10 LTS (MSI)` 后复测（2026-12-07）

经用户明确授权，本机按零停机顺序先安装通过微软官方 `winget` 清单 SHA-256 校验（`7D8DAEA48B450D4D62FCD1AC4D6FAA7AC2DB5E11ABA5061EE81B7496ADCA8C07`）的 `PowerShell-7.6.10-win-x64.msi` 至 `C:\Program Files\PowerShell\7\`（ACL 核验含 `BUILTIN\Users` 与 `ALL APPLICATION PACKAGES: ReadAndExecute`），确认可用后再卸载旧版 `Microsoft.PowerShell 7.7.0.0` MSIX，并原样复测。

### 1. Codex `0.174.0-alpha.17` `elevated` 沙箱五组闭环复测（`Error 5` → 全部 `ExitCode 0`）

| 测试项 | 可执行文件与任务 | 退出码 | 实测输出与关键发现 |
|---|---|---:|---|
| **`codex_elev_pwsh7610_fullpath`** | `C:\Program Files\PowerShell\7\pwsh.exe`（输出版本与语言模式） | **`0`** | **`CODEX_PS7610_MSI_OK` / `7.6.10` / `ConstrainedLanguage`（彻底消除 Error 5）** |
| **`codex_elev_pwsh7610_path`** | 裸命令 `pwsh.exe`（经系统 PATH 自动解析） | **`0`** | **`CODEX_PWSH_PATH_OK` / `7.6.10`（PATH 直调 100% 通过）** |
| **`codex_elev_pwsh7610_utf8`** | 沙箱内 `pwsh.exe` 默认 `Get-Content -Raw` 读 UTF-8 中文文件 | **`0`** | **`True` / 长度 `17`（沙箱内中文 UTF-8 无损读取实证通过）** |
| **`codex_elev_ps51_control`** | 系统 PS 5.1（对照组） | **`0`** | `CODEX_PS51_OK`（通过） |
| **`codex_elev_cmd_control`** | 系统 `cmd.exe`（对照组） | **`0`** | `CODEX_CMD_OK`（通过） |

> **附带一手机制发现**：Codex `elevated` 沙箱内启动的 PowerShell 自动运行于 **`ConstrainedLanguage` 模式**（拦截任意 `.NET` 静态方法调用，但放行内建 cmdlet 与常规管道/文本操作）；同时 `C:\Program Files\PowerShell\7\pwsh.exe` 存在后，亦直接命中 DSH `dsh-pwsh-local` 的第一优先查找路径（`dsh_primary_path_exists = True`）。

### 2. 部署形态前后冷启对照（8 轮正反交替，严守 `ADR-003` 不混淆变量原则）

> **方法学声明**：以下数据对比的是两个**完整部署形态组合**（`7.7.0 MSIX / .NET 11.0.0` vs 刚安装的 `7.6.10 MSI / .NET 10.0.15`），**不是**隔离封装后的纯 7.6 vs 7.7 引擎性能测试，不可据此宣称“7.6 引擎更快或更慢”。

| 测试目标 | Phase 3A 中位数 (ms) | Phase 3B 中位数 (ms) | Phase 3B 均值 / P95 (ms) | 成功次数 | 客观解读 |
|---|---:|---:|---:|---:|---|
| `cmd.exe /d /c echo OK`（负载对照） | 60.5 | **38.1** | 38.5 / 47.3 | 8/8 | 复测时本机后台负载略低 |
| `D:\Git\bin\bash.exe -c "echo OK"`（对照） | 179.2 | **185.9** | 188.4 / 210.9 | 8/8 | 基本持平 |
| `powershell.exe` 5.1（`-NoLogo -NoProfile -NonInteractive`） | 643.0 | **556.6** | 555.8 / 606.9 | 8/8 | 略降 |
| `pwsh` 非交互（`-NoLogo -NoProfile -NonInteractive`） | 1,043.7（7.7.0 MSIX alias）<br>1,109.6（7.7.0 MSIX 包内） | **1,240.0**（`7.6.10` MSI） | 1,251.3 / 1,319.2 | 8/8 | **如实记录：`7.6.10` MSI（`.NET 10.0.15`）单次冷启未快于 `7.7.0` MSIX（`.NET 11.0.0`），反高约 130–196 ms**（含 .NET 10/11、封装形态与新装二进制初次扫描因素） |
| `pwsh` 默认参数（`-Command 1`） | 1,059.2（7.7.0 MSIX） | **1,241.5**（`7.6.10` MSI） | 1,255.7 / 1,370.8 | 8/8 | 与非交互仅差 1.5 ms，确认本机零 Profile 负担 |

- **UTF-8 无 BOM 读取一致率**：本机复测 `PS 5.1` 默认 `Get-Content -Raw` 仍为 **`False`**（乱码），**`PS 7.6.10 MSI` 为 `True`**（无损）；外层主机 `chcp` 仍为 `936`，因此全局 `PYTHONUTF8=1` 与 DSH `ENCODING_PREAMBLE` 仍不可省略。
- **团队口径定调**：选择 **`PowerShell 7.6.10 LTS (MSI)`** 作为 EarthSeek 团队兼容基线，核心依据是**确定性兼容（Codex `elevated` 沙箱 `Error 5 → ExitCode 0` + 沙箱内 UTF-8 无损 + DSH 第一优先路径）与 LTS 安全生命周期（至 2028-11，修补 `CVE-2026-121675`）**，**而非**“7.6 冷启更快”；且因单次 `pwsh` 冷启约 1.24 s，**减少不必要的 Shell 派生（优先内置文件工具、`rg`/`fd`、合批只读、>5 文件单次 `python -X utf8`）仍是最大提速杠杆**。

---

## 五、后续可选 Phase 3C 实验菜单（按需经用户授权后触发）

| 候选实验 | 性质与开销 | 建议触发时机 |
|---|---|---|
| **EXP-01C：双 self-contained ZIP（`7.6.10` vs `7.7.0`）纯发行运行时隔离对照** | 零 API 成本，需下载两份约 105 MB ZIP | 仅当团队希望验证 `7.7.0` ZIP 是否在保留 .NET 11 速度同时也能通过 Codex `elevated` 沙箱时再启动 |
| **EXP-02：Codex `tool_output_token_limit`（10000 vs 4000）** | 需消耗真实模型 API 额度（3 个长日志任务交替配对） | 日常使用 Codex 频繁遇长测试日志刷屏时再启动 |
| **EXP-04：旗舰模型原生 PTC/Code Mode 批处理配对（DSH 等）** | 需消耗真实模型 API 额度（2–3 个 15+ 文件批处理任务） | 准备将团队批量文件提取工作流标准化时再启动 |
| **EXP-05：原生 LSP / ReFS Dev Drive** | 视具体研发仓库规模决定 | 进入 L2/L3 深度编码提效阶段时按需启动 |
