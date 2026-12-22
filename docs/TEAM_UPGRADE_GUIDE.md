# EarthSeek 团队 Windows 成员 AI Agent 升级改造指南

> **适用对象**：在 Windows 11 上使用 Codex、Antigravity、Claude Code、DeepSeek Harness（DSH）、ZCode、WorkBuddy 中任一款或多款 Agent 的团队成员。  
> **核心原则**：**不降模型等级、不降思考强度、不削弱沙箱与防病毒保护、全部改动可验证且按原值可回退**。  
> **实施顺序**：`Step 0 纯只读自检（2 分钟）` → `L1 必做（约 10 分钟，全员收益最高）` → `L2 可选（按个人痛点勾选）` → `L3 进阶（重度 WSL2/并发成员）` → `避开 P3 反模式`。

---

## Step 0：动手前先做 2 分钟纯只读自检（零修改、零凭证输出）

在修改任何配置前，打开 PowerShell 运行以下只读排查（**不启动 WSL 服务、不打印代理口令或全量 Git 配置、不泄露密钥**），先记录你当前机器的“原值与命中项”：

```powershell
# 1. OS 版本与补丁（决定是否满足 Codex MXC 26100.9278+ / Antigravity AppContainer 2026-08+）
$cv = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
"OS: Win11 $($cv.DisplayVersion) Build $($cv.CurrentBuildNumber).$($cv.UBR)"

# 2. PowerShell 候选路径与封装形态（识别是否命中 WindowsApps MSIX 别名）
Get-Command pwsh, powershell -All -ErrorAction SilentlyContinue | Select-Object Name, Source
Get-AppxPackage -Name '*PowerShell*' -ErrorAction SilentlyContinue | Select-Object Name, Version

# 3. 执行策略、用户名编码（是否纯 ASCII）与 bash 首位顺序
Get-ExecutionPolicy -List
"USERPROFILE_ASCII_ONLY: $($env:USERPROFILE -notmatch '[^\x00-\x7F]')"
where.exe bash 2>$null

# 4. 现代 CLI 工具与 Git 三项缓存键（严禁执行 git config --global --list 防暴露认证头）
Get-Command rg, fd, uv, git -ErrorAction SilentlyContinue | Select-Object Name, Source
foreach ($k in 'core.fsmonitor','core.untrackedCache','core.fscache') {
    "$k = $((git config --show-origin --get-all $k 2>$null) -join '; ')"
}

# 5. Python UTF-8 与 ripgrep 配置环境变量（仅查白名单，不打印代理原值）
foreach ($v in 'PYTHONUTF8','PYTHONIOENCODING','RIPGREP_CONFIG_PATH','CLAUDE_CODE_USE_POWERSHELL_TOOL','CLAUDE_CODE_GIT_BASH_PATH') {
    "$v [User] = $([Environment]::GetEnvironmentVariable($v, 'User'))"
}
```

**对照自检结果决定要改什么**：
- 已满足项（例如 `CurrentUser` 已是 `RemoteSigned` 或 `core.fscache` 已是 `true`）**直接跳过**；
- 凡改动前已有旧值的配置，**务必先记下原值与原文件备份**，回退时按原值恢复。

---

## L1 必做改造（建议全员实施：零破坏、高确定性止损）

### 1. 安装 `ripgrep (rg)` 与 `fd`，并配置全局 `.ripgreprc`（防搜爆上下文）
- **为什么必做**：避免 Agent 退化为慢速 `Get-ChildItem -Recurse` / `Select-String`（团队实机 4,051 文件实测：`fd` 快 **8.4×**，`rg` 中位快 **13.7×**、P95 快 **41.0×**）；`.ripgreprc` 在零提示词成本下截断压缩 JS / 单行大 JSON / Base64，防止单条搜索灌爆整段对话缓存（`EV-G01`、`EV-G02`）。
- **操作**：
  ```powershell
  winget install --id BurntSushi.ripgrep.MSVC --exact --source winget
  winget install --id sharkdp.fd --exact --source winget

  $rgRc = Join-Path $env:USERPROFILE '.ripgreprc'
  [System.IO.File]::WriteAllText($rgRc, "--max-columns=150`n--max-columns-preview`n--smart-case`n", (New-Object System.Text.UTF8Encoding($false)))
  [Environment]::SetEnvironmentVariable('RIPGREP_CONFIG_PATH', $rgRc, 'User')
  ```
- **验证**：重开终端运行 `rg --version`、`fd --version` 均正常返回；对超 300 字符单行文件跑 `rg` 出现省略预览。
- **回退**：卸载对应包、删除 `%USERPROFILE%\.ripgreprc` 并还原 `RIPGREP_CONFIG_PATH` 原值（原未设则置空）。

### 2. 持久化用户级 Python UTF-8 编码
- **为什么必做**：中文 Windows 默认代码页（`gb2312`/CP936）极易导致 Python 批处理读写 UTF-8 文件报编码错误或静默乱码（本机实测 PS 5.1 默认 `Get-Content -Raw` 读取中文 UTF-8 返回损坏结果 `False`；`EV-G03`）。
- **操作**（先确认本机无强依赖旧 ANSI 代码页的遗留 Python 脚本）：
  ```powershell
  [Environment]::SetEnvironmentVariable('PYTHONUTF8', '1', 'User')
  [Environment]::SetEnvironmentVariable('PYTHONIOENCODING', 'utf-8', 'User')
  ```
- **验证**：重开终端运行 `python -c "import sys; print(sys.flags.utf8_mode, sys.stdout.encoding)"` 输出 `1 utf-8`。
- **回退**：恢复两变量原值（原未设则置空）并重启终端。

### 3. 按需放行 `CurrentUser` 本地脚本策略与开启 Git 状态缓存
- **ExecutionPolicy**（仅当 Step 0 显示拦截 `.ps1` 且 `CurrentUser` 非 `RemoteSigned` 时执行，`EV-G04`）：
  ```powershell
  Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
  ```
- **Git 原生缓存、长路径与中文路径防转义**（仅补设 Step 0 中为 `unset` 的键，`EV-G05`）：
  ```powershell
  git config --global core.untrackedCache true
  git config --global core.fscache true
  git config --global core.longpaths true
  git config --global core.quotepath false
  ```
  > **防踩坑（`EV-CX01`）**：**勿默认全局开启 `core.fsmonitor true`**（桌面端 `fsmonitor--daemon` 会在 Codex Windows 沙箱内报 `fsmonitor_ipc__send_query` 跨身份管道错误）；仅对非 Codex 主力仓按需 `git config --local core.fsmonitor true`。
- **回退**：将 `ExecutionPolicy` 还原原值；对新增 Git 键执行 `git config --global --unset <key>`。

> **一键用 AI Agent 自检**：可直接加载本仓库配套的跨 Harness Skill [`.agents/skills/windows-agent-preflight`](../.agents/skills/windows-agent-preflight/SKILL.md)（详见 [`SKILLS.md`](SKILLS.md)）零写入执行全部体检并生成个性化改造清单。

### 4. 部署精简用户级全局执行守则（防试错、防重复调用、防误删）
- **为什么必做**：多组论文实证表明，冗长自动生成的规则反增 20%+ 账单，而极简聚焦的防试错守则（顶部声明“代码与实测输出优先于文档”）能显著减少盲从旧文档与重复试错（`EV-T05`、`EV-T06`）。
- **统一内容**（保存为 UTF-8 无 BOM）：
  ```markdown
  # Windows 高效执行守则

  1. 事实优先：若任何文档/规则与当前代码库或命令实测输出冲突，一律以代码实际实现与真实输出为准。
  2. 工具优先级：读/改/搜文件优先内置 Read/Edit/MultiEdit/apply_patch/Grep/LSP；命令行检索优先 rg 和 fd，禁手写 Get-ChildItem -Recurse 或 Select-String。
  3. 规避 Shell 与编码陷阱：执行前确认当前 Shell（PowerShell 或 Bash），不混用语法；在 PS 5.1 中禁写 &&/||/heredoc，也禁以 Get-Content/Set-Content 修改非纯 ASCII 源码；超过 5 个文件的批量清洗/正则替换统一用单次 `python -X utf8` 脚本完成。
  4. 抑制重复调用与缓存击穿：只读探测可合批但不把易失败试探挂在 `;` 链尾；未变文件不重复整读；单测仅跑最小受影响用例；任务中途不随意切模型、不降思考强度、不热插拔 MCP；失败回溯优先 `/rewind`。
  5. 安全与诚实：禁后台静默递归删除（rmdir /s /q、Remove-Item -Recurse -Force、rm -rf），一切失败与文件改动如实报告。
  ```
- **各端放置路径与防冲突红线**（只放到你实际使用的客户端）：
  - **Codex**：`%USERPROFILE%\.codex\AGENTS.md`（勿在同级放 `AGENTS.override.md` 覆盖它）
  - **Antigravity**：`%USERPROFILE%\.gemini\AGENTS.md`（**严禁同目录再放重复 `GEMINI.md`**，防双重加载占 20K 预算）
  - **Claude Code**：`%USERPROFILE%\.claude\CLAUDE.md`（项目根如并存 `CLAUDE.md` 与 `AGENTS.md`，须在 `CLAUDE.md` 写 `@AGENTS.md` 导入）
  - **ZCode**：`%USERPROFILE%\.zcode\AGENTS.md`（仅读全局与工作区根，不扫子目录不展开 `@import`）
  - **WorkBuddy**：`%USERPROFILE%\.codebuddy\CODEBUDDY.md`（项目级优先复用仓库根 `AGENTS.md`）
  - **DSH**：各项目工作区根目录 `AGENTS.md`

### 5. PowerShell 团队兼容性基线建议：**推荐 `7.6.10 LTS (MSI)`**（已本机闭环实证，不误归因 7.7 引擎）
- **为什么作为团队首选基线**（基于 A 级官方事实 + 团队本机 Phase 3A/3B 闭环实证，见 [`ADR-003`](decisions/ADR-003-powershell-7.6-vs-7.7-open-investigation.md) 与 [`PHASE3A_EMPIRICAL_REPORT.md`](PHASE3A_EMPIRICAL_REPORT.md)）：
  1. **LTS 稳定性与安全水位**：7.6 支持至 **2028-11**，`7.6.10` 修复了 `CVE-2026-121675`（切勿停在 `<7.6.10` 的旧补丁）；7.7.0 为 STS（.NET 11），含部分 cmdlet breaking changes 且**自 7.7.0 起微软不再提供 MSI 包**；
  2. **闭环实证消除 Codex `elevated` 沙箱 `Error 5` 与 PS 5.1 乱码**：团队实测证实，在 Win11 `26100.4652` + Codex `elevated` 沙箱下，每用户 MSIX 版 `pwsh 7.7.0` 100% 报 **`CreateProcessAsUserW failed: 5 (拒绝访问)`**；切换为系统级 `7.6.10 LTS (MSI)`（`C:\Program Files\PowerShell\7\pwsh.exe`，ACL 含 `BUILTIN\Users` & `ALL APPLICATION PACKAGES: ReadAndExecute`）后，**全路径与裸 `pwsh.exe` PATH 调用 5/5 返回 ExitCode `0`**，且沙箱内直接无损读取 UTF-8 中文文件（同时天然命中 DSH 第一优先路径）。
  3. **坦诚边界**：此推荐基于**兼容性、LTS 生命周期与标准安装路径 ACL**，而非“7.6 冷启更快”（本机实测 `7.6.10 MSI` 冷启中位约 `1.24 s`，未快于 `7.7.0 MSIX` 的 `1.04–1.11 s`）；同时注意 Codex `elevated` 沙箱内 PowerShell 自动运行于 `ConstrainedLanguage` 模式（拦截任意 `.NET` 静态方法调用，标准 cmdlet 正常）。
- **团队标准化零停机安装顺序（注意避开 `winget` 陷阱）**：
  - 勿直接跑不带版本号的 `winget install --id Microsoft.PowerShell --installer-type wix`（因 7.7.0 已无 MSI）；
  - **先装新、验通再清旧**：从微软官方 GitHub Release 下载 **`PowerShell-7.6.10-win-x64.msi`**（核对微软 `winget` 官方清单 SHA-256：`7D8DAEA48B450D4D62FCD1AC4D6FAA7AC2DB5E11ABA5061EE81B7496ADCA8C07`），安装至默认 `C:\Program Files\PowerShell\7\`（勾选加入 PATH，可选 `USE_MU=0` 不动 Windows Update）；验证 `C:\Program Files\PowerShell\7\pwsh.exe --version` 返回 `7.6.10` 后，再卸载原先的微软商店/MSIX 版（`Get-AppxPackage -Name 'Microsoft.PowerShell' | Remove-AppxPackage`）；重开终端核验 `(Get-Command pwsh -All).Source` 唯一返回 `C:\Program Files\PowerShell\7\pwsh.exe`。
- **留用 `7.7.0` 的替代路线**（若个人偏好保留 7.7.0）：① 将系统升级至 Win11 `26100.9278+` 启用 Codex MXC 沙箱；或 ② 解压官方 `PowerShell-7.7.0-win-x64.zip`（self-contained）至标准可读目录（如 `D:\Tools\PowerShell-7.7.0\`）并置于 PATH 靠前位置。

### 6. 按你实际使用的 Harness 执行确定性 L1 止血（只改你装了的工具）
- **CC Switch（若已装）**：打开 `%USERPROFILE%\.cc-switch\settings.json`（先备份），将 `sessionAutoSyncEnabled` 设为 `false`（规避 `#9719` ~90% 单核空转）；严禁把 `claudeConfigDir` 指向 `\\wsl.localhost`（`#6975`）；优先免代理直读 JSONL（`EV-G07`）。
- **OpenAI Codex**：备份 `%USERPROFILE%\.codex\config.toml`，追加 `[agents]` 限制 `max_concurrent_threads_per_session = 2`（防子代理 3×–14× 账单爆炸）；**严禁在 Windows 原生项目混挂 `\\wsl.localhost`**（`#35380`）；**仅在 Win11 Build ≥ `26100.9278` / `26200.9278` 时才评估 MXC**，低于该版本保留 `elevated`（详见 [`codex.md`](harnesses/codex.md)）。
- **Google Antigravity**：升级至 App `v2.33+`；保持 **Default/Auto**（严禁 Turbo）；**添加拦截危险递归删除命令的 `regex:` 拒绝规则**（`command(regex:rmdir.*)`、`command(regex:Remove-Item.*-Recurse.*)`）；日常压缩用 `/compact <focus>`、旁支用 `/btw`；Windows 不切 Git Bash（详见 [`antigravity.md`](harnesses/antigravity.md)）。
- **Anthropic Claude Code**：若已装 Git Bash（注意核对真实路径，如 `D:\Git\bin\bash.exe` 或 `C:\Program Files\Git\bin\bash.exe`），配置 `CLAUDE_CODE_GIT_BASH_PATH` 与 `CLAUDE_CODE_USE_POWERSHELL_TOOL=0`（规避 `#101009` 双进程 PS 启动），在 `%USERPROFILE%\.bashrc` 追加 4 行非交互 `__git*` 清理守卫（本机实测非交互登录态 `__git*` 由 83→0，交互补全不受影响），并在备份 `~/.claude/settings.json` 后按需设 `"idleCompaction": false`（详见 [`claude-code.md`](harnesses/claude-code.md)）。
- **DeepSeek Harness (DSH)**：禁用 `minimal` 持久化 pwsh；启动 `dsh web` 时显式设 `DSH_PERMISSION_MODE=workspace-write`（本机源码核实未设时默认回落 `danger-full-access`！）；`0.2.2-rc.1` 长会话勿混用 Auto+PTC；大仓用 `.gitignore` 排除大体积数据目录（详见 [`deepseek-harness.md`](harnesses/deepseek-harness.md)）。
- **智谱 ZCode**：升级至最新版（本机已见 `4.1.2`），开启“增强 Find 和 Grep”，高风险自主操作前先 Git 提交；若为中文用户名且在 Git Bash 下遇到 Exit 127（`#466` 线索），切为 CMD 并重启（详见 [`zcode.md`](harnesses/zcode.md)）。
- **腾讯 WorkBuddy**：桌面端升级至 `v5.11.4+`（本机 `5.12.3`），日常单任务按需关闭“智能体团队管理”；若同机并存 Code CLI，必须配置独立 `CODEBUDDY_CONFIG_DIR` 与 `CODEBUDDY_DISABLE_PARENT_MEMORY=1`，且不可卸载 Git Bash（详见 [`workbuddy.md`](harnesses/workbuddy.md)）。

---

## L2 可选改造（按个人工作流与痛点按需勾选）

| 可选项 | 适用人群 | 核心收益与注意事项 | 对应文档 |
|---|---|---|---|
| **安装 `uv`（多盘同卷 `UV_CACHE_DIR`）** | Python 研发与科研成员 | 包解析与虚拟环境创建远快于 `pip`；若工作区在 `D:` 等非 `C:` 盘，设 User 级 `UV_CACHE_DIR=D:\.uv-cache` 启用 NTFS 硬链接（本机实测消除跨卷 copy 告警且快 `1.52×`） | `winget install --id astral-sh.uv --exact` |
| **升级 Win11 24H2 累计更新** | 希望启用原生容器沙箱的成员 | 升至 `26100.9278+` 解锁 Codex MXC；升至 `2026-08+` 解锁 Antigravity AppContainer | [`codex.md`](harnesses/codex.md)、[`antigravity.md`](harnesses/antigravity.md) |
| **原生低 Schema LSP 插件** | 中大型 Python/C++/TS 仓库开发 | 编辑后即时反馈类型/引用报错，减少编译重试，替代重型 30+ 工具 MCP | [`claude-code.md`](harnesses/claude-code.md)、[`workbuddy.md`](harnesses/workbuddy.md) |
| **原生 PTC / Code Mode / REPL** | 高频批量处理 >5–10 份文件的成员 | 旗舰模型高扇出任务显著降轮次与中间载荷；**单步查询与弱模型严禁强用** | [`VALIDATION_PLAN.md`](VALIDATION_PLAN.md) EXP-04 |
| **Windows 11 ReFS Dev Drive** | Windows 原生大型前端/小文件构建 | Defender 异步性能模式提速小文件元数据 I/O；**严禁 `/disallowAv`**，对 WSL2 无效 | [`windows-global/README.md`](windows-global/README.md) |
| **Codex 输出截断调优 / Claude 1h 缓存** | 长日志排错 / 按量 API Key 间歇审阅用户 | 需按真实计费口径小规模配对定标（`tool_output_token_limit` / `promptCacheTtl: "1h"`） | [`VALIDATION_PLAN.md`](VALIDATION_PLAN.md) EXP-02 |
| **WorkBuddy 60/90 天保留期** | 有数据清理需求的桌面端用户 | **不可逆留存决策**（仅对新建任务生效，期满清理未保存对话且不可恢复），按需自选 | [`workbuddy.md`](harnesses/workbuddy.md) |

---

## L3 进阶改造（重度 WSL2 科研计算 / 多 Agent 并发成员）

- **WSL2 ext4 算存同域 + 官方视图桥接**（完整实测数据与底座配置见 [`wsl2-foundation/README.md`](wsl2-foundation/README.md) 及 Skill [`wsl2-agent-preflight`](../.agents/skills/wsl2-agent-preflight/SKILL.md)）：重度 POSIX / 大仓检索 / Python 数值计算放 WSL2 `ext4`（本机 4,050 文件实测：`ext4` 下 `fd 16.6ms` / `rg 46.5ms`，比 Win NTFS 快 **7.2×–10.3×**、比 `/mnt/d` 9P 快 **42×–106×**，`bwrap` 仅增 `+11.9ms`），同时避免默认 `appendWindowsPath=true` 带来的 **31.6×** 查找污染；通过 ZCode WSL Remote、Antigravity SSH Remote、DSH WSL `dsh web` 或 WSL 原生 CLI 衔接，严禁跨 `/mnt/c` 或 `\\wsl.localhost` 放活跃大仓。
- **多 Agent 并行强隔离**：同一仓库并发 ≥2 Agent 强制 `git worktree`；共享 `.git/objects`、`UV_CACHE_DIR`、`sccache`，严禁共享 `.venv`、`CARGO_TARGET_DIR` 或跨 OS SQLite WAL。
- **轻量化观测与确定性 Hooks**：按需启用原生 OTel（Claude/Codex/WorkBuddy）+ 离线解析 DSH `.jsonl.zstd` + Windows ETW / Linux `pidstat`；高频安全红线下沉为 Fail-Closed Hooks。

---

## P3 反模式排雷（全员禁止）

1. **不作为通用方案推荐第三方 CLI 有损压缩插件/代理（RTK-ML / Headroom / 原版 RTK 等）**：PointFive（`arXiv:2607.12161`）实测 `RTK-ML` 净费用反涨 `+6.8%`、`Headroom` 反涨 `+48.4%`，原版 `RTK` 为 `-2.7%` 但置信区间跨零、统计不显著（`EV-T02`）。
2. **绝不人为大幅压低自动上下文压缩阈值（如 65K–100K）**：实测任务成功率显著暴跌 `24.4 pp`（`EV-T03`）。
3. **绝不为省钱把子任务或问答降级至低等级模型/低思考强度**：直接违背团队质量底线（`C-09`）。
4. **绝不常驻挂载 30+ 工具重型图谱 MCP（如 36 工具 Serena）**：首轮白吃 11.4K+ 前缀且实测调用反增 42%（`EV-T08`）。
5. **绝不关闭 OS 沙箱或防病毒驱动换速度**（Turbo、`danger-full-access`、`--dangerously-skip-permissions`、`/disallowAv`）。
