# 本机 Phase 1 纯被动基线快照（Sanitized Baseline Snapshot）

- **采集时间**：2026-12-07（Phase 1 — Bucket B1 纯被动只读清点；完整保留改造前原始基线）
- **后续变更注记**：在完成本基线快照后，经用户批准已相继落地 Phase 2（P2-01～P2-12，含 `rg`/`fd`/`uv`、UTF-8、Git 缓存、CC Switch 止血、5 端全局守则、Claude 静态前置及切换 **`PowerShell 7.6.10 LTS MSI`**）与 Phase 3A/3B 零 API 实证；改造后当前状态详见 [`PHASE2_ROLLOUT_LOG.md`](./PHASE2_ROLLOUT_LOG.md) 与 [`PHASE3A_EMPIRICAL_REPORT.md`](./PHASE3A_EMPIRICAL_REPORT.md)。
- **合规声明**：全过程零宿主机持久配置写入、零用户 PowerShell Profile 加载执行、零本地服务启动（未运行 `wsl --status` / `wsl -l -v` / `dsh web` / `codex sandbox` / 交互会话命令）、源头字段白名单脱敏（所有路径占位符化，零凭证/口令/真实用户名输出）。
- **原始临时记录位置**：`local-snapshots/`（已由 `.gitignore` 排除，不入库）。

---

## 一、Windows 全局与 PowerShell 静态基线

| 采集域 | 观测结果（已脱敏） | 对后续阶段的直接影响 |
|---|---|---|
| **OS 基线** | Windows 11 **24H2**，Build **`26100.4652`**（注册表历史 `ProductName` 仍显示 Windows 10 Home China）；最新累计补丁 `KB5056579`/`KB5062553`/`KB5063666`（`2025-07-23`~`24`）；`LongPathsEnabled = 1` | **重大门槛发现**：当前 Build `26100.4652` **低于** Codex MXC 要求（`26100.9278+`）及 Antigravity AppContainer 要求（`2026-08+` 更新）。在升级 OS 补丁前，**严禁强设 `windows.sandbox = "mxc"`**，且 Antigravity AppContainer 可能处于不可用状态。 |
| **PowerShell 候选与安装形态** | 1. `%LOCALAPPDATA%\Microsoft\WindowsApps\pwsh.exe`（0 字节重解析点 `msix_app_exec_alias`，Appx 元数据：`Microsoft.PowerShell` **`7.7.0.0` X64 MSIX**，无 MSI/WiX、无 `Program Files\PowerShell\7\`、无 `dotnet tool`）；<br>2. `C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe`（内置 5.1，`PE 10.0.26100.1`）；<br>3. 当前执行清点所处进程为 **`5.1.26100.4652`（Desktop）**（仅代表当前进程，不外推其他二进制或 Harness）。 | 本机仅装 **PS `7.7.0.0` MSIX**，与 [`powershell-7.6-vs-7.7.md`](../research/topics/powershell-7.6-vs-7.7.md) 专题直接相关（保持中立，不降级）；同时证实当前 Antigravity 工具进程默认运行于 PS 5.1。 |
| **PowerShell Profiles** | 全部 5 处路径（`AllUsers*`、`CurrentUser*`、`%USERPROFILE%\Documents\PowerShell\Microsoft.PowerShell_profile.ps1`）均 **`exists: false`** | 零用户 Profile 冷启负担，Phase 1.5 无需优先做 Profile 耗时排查。 |
| **ExecutionPolicy** | `CurrentUser = RemoteSigned`，其余 Scope 均为 `Undefined` | **A-03 已满足**，Phase 2 无需修改。 |
| **用户名与 `where.exe bash`** | `$env:USERPROFILE` `ascii_only = true`；`where.exe bash` 返回：`1. C:\Windows\System32\bash.exe`、`2. %LOCALAPPDATA%\Microsoft\WindowsApps\bash.exe` | 英文路径（无 ZCode `#466` 中文用户名线索）；Git 实际位于 **`D:\Git`**（`D:\Git\bin\bash.exe` 存在但未入 PATH，导致 `System32\bash.exe` 排首位）。 |
| **核心 CLI 工具** | `rg`: **`not_installed`**；`fd`: **`not_installed`**；`uv`: **`not_installed`**；`sg`/`ast-grep`: **`not_installed`**；`git`: `installed`（`D:\Git\cmd\git.exe`，`2.55.0.windows.2`）；`python`: `installed`（`D:\python.exe`，`3.14.3`）；`sqlite3`: `installed`（Android SDK platform-tools，`3.50.6`） | **高杠杆 L1 缺口**：`rg`、`fd`（及按需 `uv`）完全未装，属 Phase 2 首要低风险提效项。 |
| **Git 缓存三键** | `core.fscache = true`（`file:D:/Git/etc/gitconfig`）；`core.fsmonitor = unset`；`core.untrackedCache = unset` | Phase 2 仅需补开 `core.fsmonitor` 与 `core.untrackedCache`（`core.fscache` 已开启）。 |
| **环境变量白名单** | `PYTHONUTF8`：仅 `Process=1`，`User/Machine=unset`；`PYTHONIOENCODING`：`unset`；`RIPGREP_CONFIG_PATH`：`unset`（`.ripgreprc` 不存在）；`HTTP_PROXY`/`HTTPS_PROXY`/`ALL_PROXY`/`NO_PROXY`：均 **`unset`**；`CLAUDE_CODE_USE_POWERSHELL_TOOL` 与 `CODEBUDDY_*` 白名单键：均 **`unset`** | 需在 Phase 2 持久化 `PYTHONUTF8=1`/`PYTHONIOENCODING=utf-8` 与 `.ripgreprc`；本机无全局代理环境变量（无旧 Codex elevated 代理端口冲突线索）。 |
| **CC Switch** | `installed`（Uninstall 注册表 `4.0.48`）；**`sessionAutoSyncEnabled = true`**；`claudeConfigDir_is_wsl = false` | **明确命中 `#9719` 高 CPU 隐患**（`sessionAutoSyncEnabled = true`）；未命中 `#6975`（未指向 WSL UNC）。 |
| **WSL2 静态元数据** | `wsl.exe` 存在；Appx `3.0.5.0`；`HKCU\...\Lxss` 注册 3 个 WSL2 发行版（`Ubuntu-ZCode`、`Ubuntu`、`Ubuntu-24.04`，均为 v2）；`%USERPROFILE%\.wslconfig` 存在（`memory=8GB`、`swap=32GB`、`autoMemoryReclaim` 未显式设置）；**运行态：`not_tested`** | 本机已具备 3 套 WSL2 发行版基础；全过程零 `wsl` 命令调用，服务未被激活。 |

---

## 二、六款 Harness 被动清点汇总（标准四列契约）

| 入口 | 版本来源 | 结果 | 证据范围（均属被动静态观测） |
|---|---|---|---|
| **OpenAI Codex — Desktop (MSIX)** | Appx 包元数据（`OpenAI.Codex`） | **`installed` (`26.1201.5006.0`)** | 内含 `codex.exe`、`codex-code-mode-host.exe`、`codex-windows-sandbox-service.exe`；`config.toml` 存在：`windows.sandbox = "elevated"`、`mcp_servers = 1`、`profiles = 0`、11 项内建/运行时插件启用、`allow_login_shell` 与 `agents.max_concurrent_threads_per_session` 均 `unset`、`AGENTS.md` 缺失、`.sandbox/sandbox.log` 不存在；MXC 探测 `not_tested` |
| **OpenAI Codex — 独立 PATH CLI** | `Get-Command codex` + `%APPDATA%\npm\codex.cmd` | **`not_installed`** | 仅通过 Desktop MSIX 内置二进制存在，未在全局 PATH 单独安装 CLI |
| **Google Antigravity — Desktop App** | Uninstall 注册表 + `%LOCALAPPDATA%\Programs\Antigravity\Antigravity.exe` PE 元数据 | **`installed` (`2.35.1`)** | 高于研究基准 `2.33.0`；`~/.gemini/AGENTS.md` 缺失、`GEMINI.md` 不存在（无双加载）、`datacloud_telemetry` 插件不存在；`/context` 与沙箱运行态 `not_tested` |
| **Google Antigravity — CLI (`agy`)** | `Get-Command agy, antigravity` + `Programs\Antigravity\bin` | **`not_installed`** | 未检测到独立 CLI 入口与 `antigravity-cli\settings.json` |
| **Anthropic Claude Code — CLI** | `%APPDATA%\npm\claude.cmd` → `@anthropic-ai/claude-code/package.json` | **`installed` (`2.1.327`)** | 接近研究基准 `2.1.337`；`~/.bashrc` 缺失（无 4 行补丁）、`CLAUDE.md` 与 `statusline-command.sh` 均缺失；`settings.json` 存在（`idleCompaction`、`sandbox.enabled`、`CLAUDE_CODE_USE_POWERSHELL_TOOL` 均 `unset`）；`#81519` 快照症状与 `/usage` `not_tested` |
| **Anthropic Claude Code — Desktop** | Uninstall 注册表 + Appx + `%LOCALAPPDATA%\AnthropicClaude` | **`not_installed`** | 未检测到 Claude Desktop |
| **DeepSeek Harness (DSH) — CLI** | `%APPDATA%\npm\dsh.cmd` → `@deepseek-ai/dsh/package.json` | **`installed` (`0.1.1-rc.2`)** | **显著版本偏差**：显著早于研究基准 `0.2.2-rc.5`（接近 `#2367` 历史窗口）；`~/.dsh` 存在（含 `hooks`/`plugins`/`profiles`/`logs` 等），`sessions` 不存在；`--dump-config` 与 `dsh web` `not_tested` |
| **DeepSeek Harness (DSH) — Desktop** | Uninstall 注册表（Publisher `DataElement`） | **`installed` (`0.14.0`)** | 与研究基准 `0.2.2-rc.5` 版本体系存在明显差异，须在 Phase 1.5/2 前核实对应上游发布渠道 |
| **智谱 ZCode — Desktop** | Uninstall 注册表 + `D:\ZCode\ZCode.exe` PE 元数据 (`4.1.2.11125`) | **`installed` (`4.1.2`)** | **显著版本超前**：高出研究基准 `3.18.2` 一个大版本；`vcruntime140.dll` 存在、`USERPROFILE` 纯 ASCII、近 3 份日志（`12-03`~`12-05`）Hook 报错匹配数为 `0`、`~/.zcode/AGENTS.md` 缺失；GUI 内部 Shell 设置 `not_tested` |
| **智谱 ZCode — 独立 CLI** | `Get-Command zcode` | **`not_installed`** | 与官方尚无正式独立终端 CLI 分发现状一致 |
| **腾讯 WorkBuddy — Desktop** | Uninstall 注册表 + Appx (`WorkBuddyShareTarget`) | **`installed` (`5.12.3`)** | 高于研究基准 `5.11.4`；`~/.codebuddy` 存在、`CODEBUDDY.md` 与 `settings.json` 均缺失；桌面端底层设置 `not_tested` |
| **腾讯 WorkBuddy — Code CLI (`codebuddy`)** | `Get-Command codebuddy, workbuddy` + `%APPDATA%\npm\codebuddy.cmd` | **`not_installed`** | 未安装 CLI，故不存在桌面端与 CLI 配置目录互踩风险 |

---

## 三、Phase 1 识别的高优先级行动信号（供 Phase 1.5 / Phase 2 决策）

1. **高确定性 Phase 2 L1 落地候选（本机确已缺失/命中）**：
   - 安装 **`rg` 与 `fd`** 进 PATH，并配 `%USERPROFILE%\.ripgreprc` + `RIPGREP_CONFIG_PATH`（当前完全缺失）；
   - 设置用户级 **`PYTHONUTF8=1` & `PYTHONIOENCODING=utf-8`**（当前 User 作用域未持久化）；
   - 开启 Git **`core.fsmonitor=true` & `core.untrackedCache=true`**（`core.fscache` 已开，无需重复设）；
   - 关闭 CC Switch **`sessionAutoSyncEnabled`**（实测为 `true`，命中 `#9719` 风险）；
   - 为已安装的各端部署精简用户级全局执行守则（当前六端全局 `AGENTS.md`/`CLAUDE.md`/`CODEBUDDY.md` **全部缺失**，可零冲突全新落盘）；
   - Codex `config.toml` 补充 `[agents] max_concurrent_threads_per_session = 2`（保持现有 `elevated` 沙箱，**勿在 `26100.4652` 上强切 `mxc`**）。
2. **需要暂缓或先核查再动手的项**：
   - **Windows Update（可选基础设施升级）**：若希望解锁 Codex MXC（`26100.9278+`）与 Antigravity AppContainer（`2026-08+`），需先由用户自主评估升级 Windows 11 24H2 累计更新；
   - **DSH CLI (`0.1.1-rc.2`) / Desktop (`0.14.0`) 与 Claude Code (`2.1.327`)**：需在 Phase 1.5 授权探测中核实 DSH 实际配置及 Claude Code 是否在 `2.1.327` 上仍复现 `#81519` 快照延迟后再决定是否打补丁；
   - **PowerShell `7.7.0.0` MSIX**：本机唯一 PS 7 即为 `7.7.0.0` MSIX，严守不预设降级原则；后续可在 Phase 1.5/3 观察其在本机 Codex `26.1201` / Antigravity `2.35.1` / DSH 下的实际表现。
3. **本机已天然满足、无需改造的项**：
   - `ExecutionPolicy CurrentUser = RemoteSigned`（已满足）；
   - `LongPathsEnabled = 1`（已满足）；
   - 全部 5 处 PowerShell Profile 不存在（无 Profile 冷启负担）；
   - 用户名纯 ASCII（无 ZCode `#466` 线索）、无全局代理冲突、无 Antigravity `GEMINI.md` 双加载与 `datacloud_telemetry` 故障插件、无 WorkBuddy CLI 配置冲突。
