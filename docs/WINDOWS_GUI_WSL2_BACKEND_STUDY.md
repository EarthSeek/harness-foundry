# Windows 原生桌面 GUI + WSL2 原生 Linux 后端：可行性研究与本机验证报告

- **研究与落地日期**：2026-12-07
- **研究与实施边界声明**：第一至五节基于**四份既有研究资产（R1–R4）+ 2026-12 官方一手文档（含 `antigravity.google/docs/ssh.md` 与 `sandbox.md` 原文、OpenAI Codex / ZCode / `farion1231/cc-switch` 上游源码）+ 本机零写入只读实查**形成；第六节记录经用户正式批准 **`A2（基于现有 Ubuntu 26.04，参考 A1 强隔离方案）+ B + C`** 后的实机落地、端到端验证与 CC Switch 双轨统计闭环。**全程 100% 保护 `Ubuntu-24.04`（Claude Code）、`Ubuntu-ZCode` `/etc/wsl.conf` 与 `/home/glm/.zcode/`、Windows Codex 原生轨与 `%USERPROFILE%\.gemini\antigravity\` 本机数据，严禁代启 Claude Code、未执行 Windows 更新**。
- **关联文档**：[`docs/wsl2-foundation/README.md`](wsl2-foundation/README.md) · [`docs/PHASE3A_EMPIRICAL_REPORT.md`](PHASE3A_EMPIRICAL_REPORT.md) · [`docs/SKILLS.md`](SKILLS.md) · [`research/EVIDENCE_LEDGER.md`](../research/EVIDENCE_LEDGER.md)

---

## 一、核心结论摘要（Executive Summary）

在不放弃 Windows 原生桌面交互体验、不退化为“PowerShell 反复包 `wsl.exe`”、且**完整保护既有隔离环境与 CC Switch 用量统计**的前提下，三款重点 Harness 与其余三款的“Windows GUI + WSL2 原生后端”成熟度呈现明显分化：

| 梯队 | Harness（本机版本） | 官方 Windows GUI + WSL2 原生后端机制 | 与 `automount=false, interop=false` 强隔离盘兼容？ | 推荐定位 |
|---|---|---|---|---|
| **第一梯队（推荐首选）** | **Google Antigravity** (`2.35.1`) | 官方 **`Connect over SSH`**（`v2.33.0+` 内置，经本机 `OpenSSH 9.5p1` 自动部署远端服务 `~/.antigravity-hub-server/`） | **100% 兼容**（仅走本地回环 `127.0.0.1` TCP，零 `/mnt/` 依赖） | **Windows GUI + WSL2 强隔离主力首选**：免升级 Win11 即可立即解锁 Linux 内核 Namespace 沙箱 + `Auto` 模式，支持本机/SSH 多窗口并行无缝切换 |
| **第一梯队（本机已跑通）** | **智谱 ZCode** (`4.1.2`) | 官方内置 **Remote Development → WSL**（`wsl.exe` 直接 stdio/IPC 桥接，**免 SSH**） | **100% 兼容**（本机 `Ubuntu-ZCode` 已在 `automount=false, interop=false, sshd=missing` 下实证运行） | **既有专盘延续优化**：继续专走 `Ubuntu-ZCode`（且已闭环接入本机 `AI-Usage` → CC Switch 统计），按需仅补 `rg`/`fd`/`jq`/`sqlite3` 即可提速 |
| **第二梯队（Web GUI 桥接）** | **DeepSeek Harness** (`0.14.0` / `0.2.2-rc.1`) | WSL2 原生运行 **`dsh web`**（或探索 `0.14.0` 内置 `ds-harness-remote`），Windows 浏览器直连 `127.0.0.1` | **100% 兼容**（仅走 localhost HTTP/WS，零 `/mnt/` 依赖） | 重度 POSIX/大仓需要原生 `bwrap` + Bash 时按需采用；日常 Windows 侧已加固 `DSH_PERMISSION_MODE=workspace-write` + `PS 7.6.10 MSI` |
| **审慎观察（暂勿全局切 WSL）** | **OpenAI Codex** (`26.1201.5006.0`) | 全局开关切换 Desktop 至 WSL 模式（重启生效；`0.174` 另含实验性 `app-server` / `remote-control`） | **存在硬冲突**：默认借 `/mnt/c/.../.codex` 共享 `CODEX_HOME`（依赖 `automount=true`），且命中 `#26149`/`#26766` 跨 9P 扫插件 91–177s 慢病 | **保持 Codex Desktop 运行于 Windows 原生轨**（已实证 `PS 7.6.10 MSI` 5/5 通过且保留 `computer-use` / CC Switch 完整统计）；仅在确需验证时用独立 `automount=true` 盘测试，严禁在 Windows 模式混挂 `\\wsl.localhost`（`#35380`） |
| **保持现状 / 专轨分工** | **Anthropic Claude Code** (`2.1.327`) & **腾讯 WorkBuddy** (`5.12.3`) | Claude Desktop 本机未装且其官方 WSL 会话功能受限（无插件/无集成终端/文件只读）；WorkBuddy Desktop 无官方 WSL 执行后端 | Claude Linux 盘已独立在 `Ubuntu-24.04` 闭环；WorkBuddy 专攻 Windows 原生办公 | **保护现有方案不动**：Claude 沿用已有隔离盘与静态前置（严守零代启）；WorkBuddy 专注 Windows 桌面与 Office 生态 |

---

## 二、重点三款与全六款 Harness 八维度深度核查矩阵

> 证据标注说明：**[A]** 官方文档/本机二进制与源码一手实证；**[C+]** 本机实测或明确复现的社区工程报告；**[待实机验证]** 尚未改动本机配置进行端到端连接验证的项。

### 1. Google Antigravity（Desktop App `2.35.1`）

| 核查维度 | 一手核实结论 | 证据等级 |
|---|---|---:|
| **实际运行机制** | App `v2.33.0+` 原生内置 **Connect over SSH**（本机 `2.35.1` + `C:\Windows\System32\OpenSSH\ssh.exe` `9.5p1` 已就绪）。桌面客户端经 OpenSSH（需服务端 `AllowTcpForwarding yes`）自动在远端 Linux 的 `~/.antigravity-hub-server/` 部署后端服务，项目、Agent、Worktree、终端与定制全部在 Linux 侧运行。 | **A**（官方 `docs/ssh.md` + 本机验证） |
| **环境切换方式** | **多窗口无重启并行**：按 `Ctrl+Shift+P` → `Connect to SSH Host…` 或侧边栏 `Create New Project → SSH Host…` 打开独立的 `(SSH: <host>)` 窗口；点击左下角 `SSH: <host>` → **This Computer** 即可切回或并行保留 Windows 本机窗口，互不打断。 | **A**（官方 `docs/ssh.md`） |
| **功能差异** | **完整保留**：桌面 GUI、Projects、Git Worktree、侧边终端（`Ctrl+J`）、Skills/Rules/Hooks/MCP/Plugins（含 sidecar 面板与 MCP OAuth 经 SSH 隧道转发）。<br>**明确差异**：① 侧边内置浏览器隐藏（链接在本地默认浏览器打开）；② `/browser` 附着远端 Chrome 而非 Windows Chrome；③ 语音需授权麦克风，摄像头/录屏禁用；④ 隐藏“在本地资源管理器/IDE 打开”。 | **A**（官方 `docs/ssh.md` L63–70） |
| **认证机制** | 凭据独立保存于远端 `~/.gemini/`，打开 `(SSH: <host>)` 窗口时自动唤起**本地 Windows 浏览器完成 OAuth 登录**并将凭据回写远端（支持个人 Google、Workspace、PAYG、Enterprise）；SSH 层复用 Windows `~/.ssh/config` 与 `ssh-agent`。 | **A**（官方 `docs/ssh.md` L50–52） |
| **会话连续性** | **最优**：关窗、断网、合盖休眠、App 更新重启均**不中断**远端正在执行的 Agent，重连自动续接；仅在点击 **Stop SSH Server…**（或 `wsl --shutdown` / 宿主重启）时终止。 | **A**（官方 `docs/ssh.md` L76–83） |
| **沙箱机制** | **本机高价值收益**：当前宿主 Win11 `26100.4652` 低于 AppContainer 要求（`2026-08+`），本机 Windows 端无法开启沙箱与 `Auto` 模式；接入 WSL2 后立即获得 **Linux 内核 Namespace 终端沙箱**（隔绝文件系统/宿主机进程/默认断网，敏感目录如 `~/.ssh`、`.env` 默认不可见）并直接解锁 **Default / Auto** 模式，**无需升级 Windows**。 | **A**（官方 `docs/sandbox.md` L148–175） |
| **文件系统与隔离** | 纯 Linux `ext4`（本机实测 `fd 16.63ms`、`rg 46.45ms`、`bash 5.02ms`）；**完全不依赖 `/mnt/c` 或 `interop`**，可直接接入 `automount=false, interop=false` 的强隔离盘。要求远端 `~/.bashrc` 在非交互态静默，并在 `ANTIGRAVITY_RESOLVING_ENVIRONMENT=1` 时跳过慢提示符。 | **A + C+** |
| **CC Switch 兼容** | CC Switch `4.0.48` 默认解析本地 Windows `%USERPROFILE%\.gemini\antigravity\conversations\*.db`（本机 `settings.json` 当前未配独立 Antigravity 路径覆盖）。SSH 模式下会话存放在远端 Linux `~/.gemini/antigravity/`，CC Switch 不会自动读取，**且严禁把 CC Switch 指向 `\\wsl.localhost`**；若需纳入统计，可复用本机已验证的 `sync_usage.py` 只读快照镜像模式。 | **A + C+** |
| **本机前置缺口** | 3 套 WSL2 发行版当前均**未安装 `openssh-server`**（`OPENSSH_PKG=not-installed`），且 Windows `%USERPROFILE%\.ssh\config` 不存在（`.ssh` 目录已存在）。开启仅需在选定发行版安装 `openssh-server` 并严格绑定 `ListenAddress 127.0.0.1` + 独立端口 + 仅密钥登录。 | **C+**（本机只读实查） |

---

### 2. 智谱 ZCode（Desktop `4.1.2` + `Ubuntu-ZCode`）

| 核查维度 | 一手核实结论 | 证据等级 |
|---|---|---:|
| **实际运行机制** | Desktop `4.1.2` 原生内置 **Remote Development（WSL / SSH / Docker）**。本机只读核查 `Ubuntu-ZCode` 证实：**在 `SSHD_BIN=missing`、`automount=false`、`interop=false`、`appendWindowsPath=false` 下已正常运行**（`/home/glm/.zcode/v2/` 存在完整 `tasks-index.sqlite`、`logs/2026-12-02..05.log`、`setting.json`，日志含 `stdio`/`remote-workspace-connected`/`server-management` 事件），即通过 `wsl.exe` 直接管道/IPC 通信，**无需 SSH、无需 `/mnt/` 挂载**。 | **A + C+**（本机 `Ubuntu-ZCode` 实证） |
| **环境切换方式** | 桌面端内置切换（`远程设备 → WSL` 指定发行版与普通用户），同一 Electron 客户端并行管理 Windows 本地工作区与 WSL 远端工作区。 | **A** |
| **功能差异** | 完整保留桌面 ADE 界面、Diff 审阅、`@Explore`、`/workflow` 与关窗续跑；**明确差异**：定时/闲时任务（Idle Tasks）仅支持 Windows 本地项目，不支持 WSL/远程；需关注 `~/.zcode/v2/checkpoints/` 大仓膨胀。 | **A + C+** |
| **认证机制** | WSL 发行版内独立维护 `~/.zcode/v2/credentials.json` 与 `credential-secret`（桌面端引导完成登录；`v3.18.2+` / `4.1.2` 已修复无钥匙串登录循环）。 | **A + C+** |
| **会话连续性** | 会话与指标持久化于远端 `~/.zcode/v2/tasks-index.sqlite` 与 `~/.zcode/cli/db/db.sqlite`，支持断线重连（`remote-workspace-reconnected`）。**已知痛点（`#1303` / `R3-ISSUE-026`）**：退出桌面端后 WSL 守护进程可能滞留 **1.55–1.81 GB 内存**（在本机 15.8 GB / WSL 8 GB 配额下需留意，空闲时可执行 `zcode stop --json` 回收）。 | **C+** |
| **沙箱机制** | 依赖 WSL2 发行版隔离（`Ubuntu-ZCode` 已做 `automount=false, interop=false` 强隔离）+ ZCode UI 权限确认/白名单/Hooks；发行版内当前未装 `bwrap`。 | **C+** |
| **文件系统与隔离** | 纯 Linux `ext4`，完全隔绝 Windows 磁盘。**本机实查缺口**：`Ubuntu-ZCode` 当前未装 `rg`/`fd`/`jq`/`sqlite3`/`uv`（此前为保护专盘刻意未动）。 | **C+**（本机只读实查） |
| **CC Switch 兼容** | **本机已 100% 闭环打通**：用户既有 `%USERPROFILE%\AI-Usage\sync_usage.py` + 计划任务 `\CCSwitch-UsageSync` 会在 `Ubuntu-ZCode` 运行时通过 `wsl.exe -d Ubuntu-ZCode -u glm --exec python3 -` 只读抽取 `model_usage` 表，再以 `BEGIN IMMEDIATE` 原子合并至 `%USERPROFILE%\AI-Usage\ZCode-WSL\cli\db\db.sqlite` 供 CC Switch `zcodeConfigDir` 零风险读取（停机时跳过，零唤醒、零 9P WAL 损坏）。 | **A**（本机 `sync_usage.py` 源码实证） |

---

### 3. OpenAI Codex（Desktop MSIX `26.1201.5006.0` / `codex-cli 0.174.0-alpha.17`）

| 核查维度 | 一手核实结论 | 证据等级 |
|---|---|---:|
| **实际运行机制** | Desktop 提供 WSL Agent 环境开关（`runCodexInWindowsSubsystemForLinux`），将后台 `codex app-server` 切至 WSL2 内运行；`0.174` CLI 另新增实验性 `codex app-server daemon/proxy` 与 `codex remote-control`。**关键制约**：Desktop WSL 模式默认经 `/mnt/c/Users/<user>/.codex` 挂载 Windows `CODEX_HOME` 以复用配置与认证。 | **A + C+**（官方文档 + `#26149`/`#26985` + 本机 `codex --help`） |
| **环境切换方式** | **全局级开关 + 需重启 App**：无法像 Antigravity（多窗口）或 ZCode（按工作区）那样在同一桌面端无缝并行混用 Windows 与 WSL 项目；且 **严禁**在 Windows 原生模式下打开 `\\wsl.localhost\...`（`#35380` 毒化 Windows 沙箱状态）。 | **A + C+** |
| **功能差异** | 切入 WSL 模式后，Windows 专属的 `computer-use` / `cua_node` / `node_repl.exe`（命名管道 `\\.\pipe\codex-computer-use-*`）存在跨 OS 路径/协议割裂；且启用官方插件时在 `/mnt/c/.../.codex/.tmp/plugins` 触发 **91–177 秒跨 9P 扫描阻塞**（`#26149`/`#26766`，`#26985` 拆分方案尚未在所有路径根治）。 | **C+** |
| **认证机制** | ① 共享 `/mnt/c/.../.codex` 时直接复用 Windows 认证，但要求发行版**必须开启 `automount=true`**（与 `Ubuntu-24.04` / `Ubuntu-ZCode` 的 `automount=false` **直接冲突**），且部分代理环境下 `localhost:1455` OAuth 回调易卡死；② 若在 `~/.profile` 将 `CODEX_HOME` 强制重定向到 Linux `$HOME/.codex-app` 避开 9P，则会与 Windows Desktop 认证/历史彻底分裂。 | **C+** |
| **会话连续性** | 共享 `/mnt/c` 时与桌面端连续但性能崩塌；拆分至 Linux `CODEX_HOME` 时历史各自独立，需手动切换或依赖未来官方 `#26985` / 远端 `app-server` 成熟。 | **C+** |
| **沙箱机制** | WSL2 模式采用 Linux **`bubblewrap`**（`0.115+` 停支 WSL1；本机实测 `bwrap` 仅 `16.93 ms`），明显快于 Windows `elevated`；但本机 Windows 原生轨经切换 `PowerShell 7.6.10 LTS MSI` 后 `elevated` 沙箱已 **5/5 ExitCode `0`** 稳定可用。 | **A + C+**（本机实测） |
| **文件系统与隔离** | 代码虽可放 Linux `ext4`，但 Desktop 默认把 `CODEX_HOME` 锚定在 `/mnt/c`（9P 慢区），与我们刚实证的“零 9P、零 `/mnt/` 依赖”原则背道而驰。 | **C+** |
| **CC Switch 兼容** | Windows 原生轨 `%USERPROFILE%\.codex` 已被 CC Switch `4.0.48` 100% 原生支持；若将 `CODEX_HOME` 拆分进 WSL2，CC Switch 当前（`unifyCodexSessionHistory: false`）不会自动合并 Linux 会话，需额外扩展 `sync_usage.py` 做 JSONL 镜像同步。 | **A + C+**（本机配置核查） |

---

### 4. 其余三款 Harness 补充定位（保证六端全景一致）

| Harness | 官方 Windows GUI + WSL2 机制 | 本机实机结论与边界 |
|---|---|---|
| **DeepSeek Harness (`0.14.0` / `0.2.2-rc.1`)** | 在 WSL2 原生运行 `dsh web`，Windows 浏览器直连 `127.0.0.1:<port>`（保留 Web GUI、原生 Bash + `bubblewrap`、兼容 `automount=false`）；本机 `DSH Desktop 0.14.0` 目录已内置 `dsh-api-remote-access` / `dsh-api-remotes` / `ds-harness-remote` 模块（持续跟踪官方远程成熟度）。 | Windows 侧已加固 `DSH_PERMISSION_MODE=workspace-write` + `PS 7.6.10 MSI`；重度 Linux 仓可按需在 `Ubuntu-24.04` 跑 `dsh web`（独立 `~/.dsh`，如需入 CC Switch 再补日志同步）。 |
| **Anthropic Claude Code (`2.1.327`)** | 官方 Claude Desktop WSL 会话存在明显体验阉割（无 Plugins、无集成终端、文件面板只读），且本机**未安装 Claude Desktop**；主力隔离方案已在 `Ubuntu-24.04` 运行并经 `sync_usage.py` → `Claude-Combined` 接入 CC Switch。 | **严守零代启禁令与保护现有隔离盘**：维持现状不动，Windows 静态前置与 `Ubuntu-24.04` 底座均已齐备。 |
| **腾讯 WorkBuddy (`5.12.3`)** | 桌面端 `5.12.3` **无官方公开 WSL2 执行后端开关**（仅独立 CLI `codebuddy` 支持 Linux/WSL2 二进制，本机未装）。 | **专职 Windows 原生桌面与 Office 生态**（148 条文件沙箱规则 + `enableModelOptimization=false` 已健康），不强行套 WSL2。 |

---

## 三、现有隔离环境与 CC Switch 用量统计兼容性深度核验

本机只读审计揭示了极其关键的**既有生产资产**（正式配置前必须 100% 保护）：

1. **三套 WSL2 发行版已天然形成清晰隔离梯度**：
   - **`Ubuntu-24.04`（`earthseek`）**：`automount=false, interop=false, appendWindowsPath=false`（硬隔离盘，已含 `rg`/`fd`/`uv 0.13.13`/`jq`/`sqlite3`/`bwrap`/`socat`/`inotify=512` 与现有 Linux Claude 环境）；
   - **`Ubuntu-ZCode`（`glm`）**：`automount=false, interop=false, appendWindowsPath=false`（ZCode 专属托管隔离盘）；
   - **`* Ubuntu`（26.04，`root`）**：`automount=true, appendWindowsPath=false`（已含 `rg`/`fd`/`uv 0.13.13`/`jq`/`sqlite3`/`socat`/`bwrap`/`socat`/`inotify=512`，无 Windows PATH 污染，保留 `/mnt/` 访问能力）。
2. **本机既有 CC Switch `4.0.48` 用量统计桥接机制（最佳实践实证）**：
   - 本机已部署 `%USERPROFILE%\AI-Usage\sync_usage.py` 与计划任务 `\CCSwitch-UsageSync`，采用了**防唤醒 + 防 9P SQLite 损坏**的正确范式：
     - 仅在目标发行版处于 `Running` 状态（或每日首次 `--full`）时拉取，避免 `cc-switch#6975` 周期唤醒 `VmmemWSL`；
     - SQLite 类数据（如 ZCode `db.sqlite`）**在 WSL 内用 `python3` 只读导出 JSON 后在 Windows 本地原子合并**，彻底规避 `cc-switch#8205` 跨 9P WAL 锁损坏；
     - JSONL 追加写日志（如 Claude）以原子临时文件校验尾行完整性后镜像至本地 `%USERPROFILE%\AI-Usage\` 供 CC Switch 读取。
   - **重要约束**：任何新增的 WSL2 后端（如 Antigravity SSH 或未来 Codex/DSH WSL）若希望纳入 CC Switch 统计，**必须延续此“WSL 内只读抽取 → 本地镜像目录”模式**，严禁把 CC Switch 路径直接指向 `\\wsl.localhost\...`。

---

## 四、候选正式配置方案（待你审批后再动手，零擅自迁移）

基于上述实证，推荐**分步推进、零破坏既有隔离**的三项可选正式配置方案（可任选其一或组合审批）：

### 方案 A（强烈推荐 · 最高收益）：为 Antigravity `2.35.1` 开通本地回环 `Connect over SSH` → WSL2
- **核心价值**：保留完整 Antigravity Windows 桌面体验、支持本机与 WSL2 多窗口并行秒切、**免升级 Windows 即刻解锁 Linux 内核 Namespace 沙箱 + `Auto` 模式**、享受 `ext4` `7×–10×` 检索加速与 `5 ms` Shell 派生，同时**100% 保留 `automount=false, interop=false` 强隔离**。
- **目标发行版二选一**：
  - **选项 A1（推荐复用已完善主盘 `Ubuntu-24.04` / `earthseek`）**：在 `Ubuntu-24.04` 安装 `openssh-server`，配置仅监听 `127.0.0.1:2224`、`PasswordAuthentication no`、`PubkeyAuthentication yes`、`AllowTcpForwarding yes`（仅 systemd 启动 `ssh`，**零改动 `/etc/wsl.conf`，不碰既有 Claude 环境**），并在 Windows `~/.ssh/config` 新增 `Host wsl-earthseek` 免密别名。
  - **选项 A2（极致隔离：在 `Ubuntu` 26.04 新建普通非 root 用户）**：如不愿在 `Ubuntu-24.04` 运行 `sshd`（或希望完全独立于现有项目盘），可在 `Ubuntu` 26.04 创建普通用户并启用同款仅回环 `sshd`（缺点：需在两端维护独立项目副本）。
- **风险与回退**：极低风险、100% 可逆（停止并卸载 `openssh-server`、删除 `~/.ssh/config` 对应 `Host` 块与远端 `~/.antigravity-hub-server` 即可彻底还原）；唯一功能取舍是 SSH 窗口内不显示侧边内置浏览器（需要浏览器子代理时直接在同屏 `This Computer` 本地窗口操作即可）。

### 方案 B（低风险高确定性）：保持 ZCode `4.1.2` 专走 `Ubuntu-ZCode`，仅为其补齐 Linux CLI 底座
- **核心价值**：不动 ZCode 任何配置、不动既有 `AI-Usage\ZCode-WSL` 与 CC Switch 统计；仅为 `Ubuntu-ZCode` 补装 `ripgrep`、`fd-find`（+ `/usr/local/bin/fd` 软链）、`jq`、`sqlite3`、`.ripgreprc` 与 Git `untrackedCache`/`quotepath=false`（与 `Ubuntu-24.04` 对齐），并记录空闲回收内存命令 `zcode stop --json`。
- **风险与回退**：近乎零风险（仅标准 Ubuntu `apt` 包，不动 `glm` 现有 `.zcode` 数据）。

### 方案 C（稳健克制）：Codex Desktop 维持 Windows 原生轨，暂不强切全局 WSL 模式
- **核心依据**：本机 Codex Desktop Windows 原生轨已通过 `PowerShell 7.6.10 LTS MSI` 实证闭环（`elevated` 沙箱 5/5 通过 + 保留 `computer-use` + CC Switch 原生统计无损）；而 Codex Desktop WSL 模式当前受限于“全局切换需重启 + 依赖 `/mnt/c` `automount=true` + `#26149`/`#26766` 91–177s 跨 9P 插件扫描慢病”。
- **长期观察点**：待 OpenAI 上游正式落地 `#26985`（`CODEX_HOME` 持久化与运行时缓存拆分）或开放按项目远程连接 `codex app-server` 后，再在 `Ubuntu` 26.04 测试评估，**绝不拿稳定主力环境试错**。

---

## 五、可复用 Agent Skill 沉淀（已完成端到端实证闭环）

严格遵循 [`ADR-005`](decisions/ADR-005-cross-harness-agent-skills-standard.md)“先端到端实证、后沉淀”的原则，在完成下方第六节全部实机验收后，已将跨端执行环境选型、Windows GUI + WSL2 后端加固避坑与 CC Switch 零唤醒 WAL 镜像规范沉淀为第 3 项跨 Harness 可复用 Skill：
- **单一事实源**：[`.agents/skills/windows-wsl-dual-track-routing/SKILL.md`](../.agents/skills/windows-wsl-dual-track-routing/SKILL.md)
- **零复制挂载**：已通过免管理员 NTFS Junction 挂载至全部 5 处 Windows 用户全局技能目录（覆盖全 6 款 Harness），并同步至 `Ubuntu` 26.04 `/home/dev/.agents/skills/` 与 `~/.gemini/config/skills/`。

---

## 六、批准方案（A2 + B + C）与 CC Switch 双轨统计实机落地及验收记录（2026-12-07）

### 1. 方案 A2（现有 `Ubuntu` 26.04 + A1 强隔离方案）：Antigravity `2.35.1` 双轨并行

不新建发行版，在已具备 Stage B 底座的 `Ubuntu` 26.04 上按 A1 强隔离标准完成加固并保留本机 Windows Native 窗口并行：

| 验收项 | 落地配置与关键避坑 | 实测验收结果 |
|---|---|---|
| **非 root 强隔离用户与 `/etc/wsl.conf`** | 新建普通用户 `dev`（UID `1000`，无 `sudo`、锁定密码），配置 `/etc/wsl.conf`（备份 `/etc/wsl.conf.pre-a2.bak`）：`systemd=true`、`default=dev`、`automount.enabled=false`、`mountFsTab=false`、`interop.enabled=false`、`appendWindowsPath=false`，复配 `dev` 的 `.ripgreprc`/Git/`.bashrc`（守卫 `ANTIGRAVITY_RESOLVING_ENVIRONMENT=1`） | `USER=dev UID=1000`、`SUDO=NO`、`MNT_C_CNT=0`/`MNT_D_CNT=0`（零 drvfs/9P 挂载）、`INTEROP_SOCK=NONE`、`WIN_PATH_ENTRIES=0`；`rg`/`fd`/`jq`/`sqlite3`/`uv`/`bwrap`/`socat` 全就绪 |
| **修复 Ubuntu 26.04 `ssh.socket` 陷阱** | Ubuntu 24/26 默认 `ssh.socket` 绑定 `0.0.0.0:22` 且忽略 `sshd_config` 的 `Port`/`ListenAddress`。写入 `/etc/ssh/sshd_config.d/99-antigravity-wsl.conf`（`Port 2224`、`ListenAddress 127.0.0.1`、`PermitRootLogin no`、`PasswordAuthentication no`、`PubkeyAuthentication yes`、`AllowUsers dev`、`AllowTcpForwarding yes`），执行 `systemctl disable --now ssh.socket && systemctl mask ssh.socket && systemctl enable --now ssh.service` | `ss -tln` 确认**仅监听 `127.0.0.1:2224`**（`0.0.0.0:22` 彻底关闭） |
| **修复 WSL2 闲置停机冷启陷阱（`ProxyCommand`）** | WSL2 空闲约 8 秒自动停机（裸连 `127.0.0.1:2224` 报 `Connection refused`）。在 `Ubuntu` 内部署 `/usr/local/bin/wsl-ssh-proxy`（等待 `127.0.0.1:2224` 就绪后 `exec socat`），并在 Windows `%USERPROFILE%\.ssh\config`（ACL 锁定、独立密钥 `id_ed25519_wsl_ubuntu26`）配置 `Host wsl-ubuntu26` + `ProxyCommand C:\Windows\System32\wsl.exe -d Ubuntu -u dev -- /usr/local/bin/wsl-ssh-proxy` | `Ubuntu Stopped` 态冷启 SSH（带 `ANTIGRAVITY_RESOLVING_ENVIRONMENT=1 bash -l -i`）：**ExitCode `0`，耗时 `4,977.2 ms`**；热连接 **`462.6 ms`**；空闲后仍可自动回收至 0 MB 内存 |
| **Antigravity 真实端口转发与 SOCKS5 验通** | 查证本地 `Antigravity\resources\app.asar` 确认为 `ssh -T -D 127.0.0.1:<socks> -- <host> sh -s` | 实测 `ssh -L` 返回 `ANTIGRAVITY_SSH_TCP_FWD_OK`（`RC=0`）；实测 `ssh -T -D 127.0.0.1:18926 -- wsl-ubuntu26 sh -s` SOCKS5 握手 `0500` + `CONNECT_REP_STATUS=0` + **`SOCKS5_OK`** |
| **非 root Linux 命名空间沙箱** | 免升级 Windows `26100.4652`，验证 `dev`（UID `1000`）内核命名空间权限 | `BWRAP_OK=1`（`bwrap 0.11.1`）与 `UNSHARE_OK=1`（`unshare --user --map-root-user --mount --pid --fork`）双通过 |

- **用户端启用方式**：在 Antigravity 桌面端按 `Ctrl+Shift+P` → **`Connect to SSH Host…`** → 选择 **`wsl-ubuntu26`** 即可打开独立 `(SSH: wsl-ubuntu26)` 窗口（左下角随时在 `This Computer` 与 `SSH: wsl-ubuntu26` 间并行切换）。
- **精确回退**：删除 `%USERPROFILE%\.ssh\config` 中 `Host wsl-ubuntu26` 块与 `id_ed25519_wsl_ubuntu26*`；在 `Ubuntu` 中 `systemctl disable --now ssh.service`、用 `/etc/wsl.conf.pre-a2.bak` 还原 `/etc/wsl.conf` 并 `wsl --terminate Ubuntu`。

#### 真实开源项目实战验收与 Linux 沙箱挂载边界（2026-12-08，`pallets/flask`）

在 Antigravity 桌面端实际连接 `(SSH: wsl-ubuntu26)`，于 `/home/dev/projects/wsl2-acceptance-test`（`ext4`）对真实仓库 `pallets/flask`（`3.2.0.dev`，264 条目 / 65 个 `.py`）完成端到端开发测试验收：

| 验证环节 | 沙箱模式 | 实测结果与耗时 |
|---|---|---|
| **默认 Linux Namespace 沙箱隔离** | 默认沙箱（**未升级 Win11 `26100.4652`**） | 主机名隔离为 `sandbox`、`/` 隔离 `tmpfs`、默认拦截外网 DNS（`git clone`/`uv sync` 均被阻断）、禁止嵌套 `CLONE_NEWUSER`、隐藏宿主机 `~/.gemini/antigravity/conversations/` |
| **文件发现 (`fd`) & 全文检索 (`rg`)** | 默认沙箱 | `fd` 全仓 `0.03 s` / 源码 `0.02 s`；`rg` 三次全仓检索均为 **`0.02 s ~ 0.03 s`** |
| **Python 3.14.4 环境与依赖 (`uv 0.13.13`)** | `uv venv` 沙箱 / `uv sync` 联网宿主机 | `uv venv` **`0.21 s`**；`uv sync --frozen` 拉取 14 包 `5.63 s`、**安装 14 包仅 `37 ms`** |
| **结构化管道 (`jq` + `sqlite3` WAL)** | 默认沙箱 | 24 模块 / 9,566 行 AST 聚合入 SQLite WAL，`PRAGMA quick_check = ok` |
| **全量单测 (`pytest`)** | **默认沙箱** | **`494 passed in 3.14 s`**（墙钟 `5.29 s`，零失败、零警告） |

**实测捕获的 2 项 Antigravity Linux 沙箱挂载边界与闭环修复**：
1. **`RIPGREP_CONFIG_PATH` 沙箱可见性问题与修复（W-09）**：Antigravity Linux 沙箱将 `$HOME` 换为选择性 `tmpfs`，未挂载 `/home/dev/.ripgreprc`，导致沙箱内裸跑 `rg` 报 `os error 2` 且 `--max-columns=150 --smart-case` 失效。已改为只读系统路径 **`/etc/ripgreprc`（`0644`）** 并更新 `/etc/profile.d/earthseek-agent-env.sh` 与 `/home/dev/.bashrc` 指向 `RIPGREP_CONFIG_PATH="/etc/ripgreprc"`；经 `--tmpfs /home/dev` 沙箱模拟实测 `RC=0`、`SANDBOX_RG_ERR=False`、`SANDBOX_MAX_COLUMNS_ACTIVE=True`（413 字符行截断至 `181` 字符）。
2. **Skill 附属 `scripts/` 挂载边界与跨端分发分工**：沙箱内仅挂载 Skill 的 `SKILL.md`，未自动绑定挂载 `scripts/` 子目录（如 `wsl2-preflight.sh` 需读宿主机状态，脱离沙箱执行属预期安全边界）；同时 `windows-agent-preflight` 仅面向 Windows PowerShell，刻意仅挂载于 Windows 侧，WSL2 端仅部署 Linux/双轨适用的 2 项 Skill。

### 2. 方案 B（`Ubuntu-ZCode` 只增不改 CLI 底座）与方案 C（Codex Windows 原生轨）

- **方案 B（已验收）**：在 `Ubuntu-ZCode` 仅增装 `ripgrep 14.1.0`、`fd-find 9.0.0`（+ `/usr/local/bin/fd -> /usr/bin/fdfind`）、`jq 1.7`、`sqlite3 3.45.1`，为 `glm` 配置 `.ripgreprc`、`/etc/profile.d/earthseek-agent-env.sh` 与 Git `core.untrackedCache=true` / `core.quotepath=false`（备份 `.bashrc.pre-agent-opt.bak`）。核验 `/etc/wsl.conf` 逐字节未改、`/home/glm/.zcode/cli/db/db.sqlite` 只读查询 `model_usage = 2,483` 行完好。
- **方案 C（稳健保留）**：OpenAI Codex Desktop `26.1201.5006.0` 完整保留于已 5/5 验通的 Windows 原生轨（`PowerShell 7.6.10 LTS MSI` + `elevated` 沙箱 + `computer-use` + CC Switch 原生统计）。

### 3. CC Switch `4.0.48` Antigravity 双轨统计兼容闭环（零触碰本机 live 目录）

- **一手源码实证（`farion1231/cc-switch` `session_manager/providers/agy.rs` & `session_usage_agy/native_models.rs` + 本机 `cc-switch.exe` 核验）**：
  - CC Switch `4.0.48` 无 `agyConfigDir` 覆盖键，但**原生扫描 4 处 Antigravity 根目录**：`~/.gemini/antigravity`（Desktop App）、`~/.gemini/antigravity-cli`、`~/.gemini/antigravity-ide`、`~/.gemini/antigravity-acp`，且同时读取 `brain/<uuid>/.system_generated/logs/transcript_full.jsonl` 与 `conversations/<uuid>.db`（解析 `steps`/`gen_metadata` 精确还原模型与 Token）；
  - 核验本机 `Antigravity\resources\app.asar` 证实 Windows Desktop App 引用 `antigravity-ide`（7 处，向导检测），而对 **`antigravity-acp` 与 `antigravity-cli` 引用均为 `0`**，且 `%USERPROFILE%\.gemini\antigravity-acp` 原不存在。
- **零碰撞架构落地（已备份原稿 `local-snapshots/phase2-backups/2026-12-07/sync_usage.py.bak`）**：
  1. 以**真实目录（`0x10`）**创建 **`%USERPROFILE%\.gemini\antigravity-acp\{brain,conversations}`** 作为远端镜像目标，并建立反向免管理员 NTFS Junction **`%USERPROFILE%\AI-Usage\Agy-WSL` → `%USERPROFILE%\.gemini\antigravity-acp`** 便于在 `AI-Usage\` 下统一查阅（**关键实证踩坑**：最初将 `.gemini\antigravity-acp` 设为 Junction `0x410` 时，CC Switch `4.0.48` 在连续两轮定时同步中均静默跳过；将其改为真实目录后立即于下一轮同步一次识别并全量入库；全程**零触碰本机 `.gemini\antigravity`、`.gemini\antigravity-ide` 与 `.gemini\antigravity-cli`**）；
  2. 扩展 `%USERPROFILE%\AI-Usage\sync_usage.py`（延续 `\CCSwitch-UsageSync` 既有 30 分钟/登录定时任务）：仅在 `full or "Ubuntu" in running` 时运行（停机零唤醒），在 WSL 内对 `conversations/<uuid>.db` 执行只读 `sqlite3.backup()` + `PRAGMA journal_mode=DELETE` 折叠 WAL 生成单文件快照，回传 Windows 后经 `PRAGMA quick_check == "ok"` 校验再原子替换至 `.gemini\antigravity-acp`，并对 `transcript_full.jsonl` 施加尾部断行剥离与防截断保护，忽略 0 字节 `-wal` mtime 波动保持幂等。
- **隔离 WAL 自测 + 真实任务端到端入库闭环验收（2026-12-08）**：
  - 隔离 WAL 自测（含 `16,512 B` 未 checkpoint `-wal` 数据与故意截断的 JSONL 尾行）：WAL 独有行 100% 保留、`JOURNAL_MODE=delete`、`QUICK_CHECK=ok`、`WIN_WAL_EXISTS=False`、断行剥离正确；
  - 生产定时任务实跑（`Ubuntu` 空闲期与真实任务后）：空闲期 `01:55` 输出 `Ubuntu stopped; skipped`（零唤醒）；真实 `pallets/flask` 验收完成后 `02:25` 自动同步 `transcripts=1 dbs=1 total_sessions=1`（`success=True`，`1.1s`）；
  - **CC Switch `4.0.48` 实库入账验证**：将 `.gemini\antigravity-acp` 改为真实目录后，CC Switch 自动完成扫描入库，`session_log_sync` 由 `37 → 38` 条（新增 `agy:%USERPROFILE%\.gemini\antigravity-acp\brain\<uuid>\.system_generated/logs/transcript_full.jsonl`，状态 `v5:...:1212416:0:0` 证实 WAL 折叠库与转录双命中），`proxy_request_logs`（`app_type='agy'`）精确入账远端全部 **`14/14` 步**（`gemini-4-neon-high`，`input=62,304` / `output=19,050` / `cache_read=470,008` / `\$0.5432`），与本机 Windows Native Antigravity 会话完全并行无碰撞，且既有 Claude / ZCode 统计链路 100% 完好。
- **精确回退**：执行 `[System.IO.Directory]::Delete("$env:USERPROFILE\AI-Usage\Agy-WSL")` 拆除反向联接、移除 `%USERPROFILE%\.gemini\antigravity-acp`，并用 `sync_usage.py.bak` 还原 `%USERPROFILE%\AI-Usage\sync_usage.py`。

---

## 九、Antigravity `2.38.0` 升级排障与 SSH 远程外部能力（Notion / Google Drive / 原生联网搜索）实证（2026-12-08）

在将 `(SSH: wsl-ubuntu26)` 投入长期课程复习与学习工作流时，恰逢 Antigravity 桌面端由 `2.35.1` 升级至 **`2.38.0.0`**，端到端实测暴露并根治了三项高发机制性陷阱，同时完成了三项外部能力的真实调用验收：

### 1. 三项升级与远程插件机制性故障根因及闭环修复

| 症状 | 实证根因（日志与实测证据） | 根治方案与提速结果 |
|---|---|---|
| **Antigravity 升级 `2.38.0` 后连 `wsl-ubuntu26` 报 `CONNECTION_FAILED: Timed out`** | 终端 `ssh wsl-ubuntu26` 实测 `1.52 s` 正常；真正阻塞在远端 `agy_download` 用单连接 `curl` 拉取 `230.7 MiB` 的 `2.38.0` `language_server-linux-x64` 时遭遇 `storage.googleapis.com` 单连接限速 **`0.09 MiB/s`**（需约 42 分钟），同时占着 `install.lock.d` 锁导致重试均超时。 | 复用 [`extras/wsl-agy/wsl_agy_prewarm.py`](../extras/wsl-agy/wsl_agy_prewarm.py) 24 路官方分片 `Range` 下载（**`2.97 MiB/s`、提速 33×、`77.7 s`**），校验完整字节、SHA-256、ELF x64 与 `ldd` 后原子写入 `~/.antigravity-hub-server/bin/2.38.0-x64/language_server` 并清锁，复测 `ssh` **`997 ms`** 秒通。 |
| **Marketplace 安装 Google Drive / Google Docs 一直转圈（Notion 却秒装）** | `Notion` 为纯远程 HTTPS MCP 插件无二进制；`2.38.0` 的 `gdrive` / `gdocs` 改用 `binaries.json` 摘要校验机制，安装时 `plugin_binaries.go` 单连接下载 `39.3 MiB` / `40.3 MiB` 二进制至 `~/.gemini/antigravity/plugin_bin/` 同样受限速拖垮并报 `context canceled`。 | 通过 [`extras/wsl-agy/wsl_agy_prewarm.py`](../extras/wsl-agy/wsl_agy_prewarm.py) 20 路分片并行预置（`gdrive` `23.6 s` / `1.66 MiB/s`、`gdocs` `50.6 s` / `0.80 MiB/s`），100% 匹配 `binaries.json` 官方 SHA-256，重启远端 SSH Server 后再次点击 `+` 秒级完成安装。 |
| **点击 Google Drive / Docs Sign in 报 `listen EADDRINUSE 127.0.0.1:42719`** | **WSL2 默认 `localhostForwarding=true` 与 SSH OAuth Relay 撞车**：Linux 侧 `language_server` 刚绑定 `127.0.0.1:42719`，Windows 侧 **`wslrelay.exe`** 瞬间抢占同一端口；Antigravity 随后建 SSH 回调转发监听 `127.0.0.1:42719` 撞上 `wslrelay.exe` 直接失败。（Notion 走公网 `https://antigravity.google/oauth-callback` 故不受影响。） | 经用户授权在 `%USERPROFILE%\.wslconfig` `[wsl2]` 永久写入 **`localhostForwarding=false`**（备份 `.wslconfig.pre-oauth-relay.bak`）并 `wsl --shutdown`；因 `wsl-ubuntu26` 走 `ProxyCommand + socat` 回环通道不依赖 `localhostForwarding`，复测冷启 **`7,322 ms`**、`WIN_PORT_2224_HIJACKED=NO`，`gdrive` / `gdocs` 立即经官方 SSH OAuth Relay 弹出 Windows 浏览器完成授权并持久化至 `/home/dev/.config/antigravity/plugin-secrets.json`。 |

### 2. 三项外部能力在 SSH 远程工作区的继承核查与真实调用验收

依据官方 `ssh.md` 规范与 `Ubuntu` 26.04 实测：**SSH 远程工作区仅加载 Linux 宿主 `~/.gemini/`，不自动继承 Windows 本地插件/MCP/OAuth 授权，优先通过远程窗口 Marketplace + 官方 SSH OAuth Relay 独立授权**（避免跨 OS 搬运令牌与二进制不兼容）：

| 外部能力 | 是否继承 Windows | `(SSH: wsl-ubuntu26)` 真实调用验证结果 | 长期使用注意事项 |
|---|---|---|---|
| **Notion MCP**（`notion@antigravity-plugins-partners`） | ❌ 否（远程官方安装 + SSH OAuth Relay） | ✅ **实通**：`notion_notion/notion-get-self` 返回认证工作空间与用户身份（耗时 **`~18 s`**） | 走公网 HTTPS OAuth 回调，不受 `wslrelay` 影响 |
| **Google Drive / Google Docs**（`gdrive` / `gdocs` 官方插件） | ❌ 否（Linux 独立二进制 + 独立 OAuth） | ✅ **认证与 Linux 沙箱代理链路实通**：`list_plugin_accounts` 确认双插件 OAuth2 就绪（`~1 s`）；Linux 终端沙箱内 `gdocs --version` 返 `cl/999922155`（`~3 s`）；沙箱内 `gdrive readonly recent --max 2`（`~4 s`）成功穿透沙箱抵达 `drive.googleapis.com` 并返回真实上游响应 | 实测在 Windows 与 WSL2 均观察到 Google 官方共享 OAuth 客户端（`project_number:1071006060591`，全网共享 `12,000 req/min`）偶发瞬时 `403 RATE_LIMIT_EXCEEDED`，间隔数秒重试即恢复正常（非配置或授权故障） |
| **原生联网搜索（`search_web`）** | ✅ 开箱即用（随远端 Google 登录生效） | ✅ **实通**：查询 `"Antigravity Connect over SSH official docs"`（耗时 **`~6 s`**）返回完整摘要与 7 条官方/社区来源链接 | 由远端 `language_server` 在终端 `bwrap` 沙箱之外直连 Google 后端，不受 Linux 终端沙箱断网限制 |

### 3. 二次复发实证：`2.42.0` 动态 `/releases` 解析演化与 Win11 `26100.9711` / WSL `3.0.5` 排障（2026-12-19）

在 Windows 系统更新（`26100.4652 → 26100.9711`，WSL `3.0.5.0`）同期，Antigravity 桌面端自动升级至 **`2.42.0.0`**，`Connect to SSH Host (wsl-ubuntu26)` 第二次出现完全相同的 `CONNECTION_FAILED: Timed out connecting to wsl-ubuntu26`。本机日志与源码实证提炼出 4 条高复用规律：

1. **假象排除（非 Windows 更新破坏 SSH）**：终端直连 `ssh wsl-ubuntu26` 耗时仅 **`598 ms`**（`SSH_OK`）；`main.log` 证实两次连接均在 `8.7 s` 内进入 `Checking → Downloading the Antigravity server on wsl-ubuntu26…`，并精确在 **`15 分钟`（`REMOTE_UPLOAD_TIMEOUT_SEC = 15 * 60`）** 处超时代替（`04:02→04:17`、`06:36→06:51`），在远端留下空目录 `~/.antigravity-hub-server/bin/2.42.0-x64/`。
2. **服务端体积持续膨胀放大超时概率**：`language_server-linux-x64` 已从 `2.38.0` 的 `230.7 MiB` 增长至 `2.40.0` `239.2 MiB`、`2.41.1` `255.6 MiB`、**`2.42.0` `267.52 MiB`**（`280,519,656 B`），单连接若低于 **`0.30 MiB/s`** 即必然撞上 15 分钟硬超时。
3. **`2.42.0` URL 架构演化与预热脚本升级**：`2.42.0` 的 `app.asar` 不再硬编码完整 GCS 下载链接，而是通过 `package.json` 版本号 + `DEFAULT_UPDATER_BASE_URL/releases` 动态查询 `execution_id` 再拼接 `PUBLIC_ARTIFACT_BASE_URL`。已升级 [`extras/wsl-agy/wsl_agy_prewarm.py`](../extras/wsl-agy/wsl_agy_prewarm.py) 同时兼容 `<=2.38` 静态链接与 `>=2.40/2.42+` 动态 `/releases` 解析，并加入等字节幂等跳过；实测 20 路分片 `172.7 s`（`1.55 MiB/s`）拉完 `267.52 MiB` 并校验 64 位 ELF、`dev:dev 755`、`ldd missing=0`、无残留锁及 `ssh -T -D` SOCKS5（`1,319.5 ms`）。
4. **Win11 `26100.9711` / WSL `3.0.5` 的 UTF-16LE `stderr` 陷阱**：系统更新后 `wsl.exe` 在 `stderr` 输出非致命 UTF-16LE 中文提示（`无法检测嵌套虚拟化支持，错误：ERROR_INVALID_DATA`），不影响 OpenSSH `ProxyCommand` 协议通道，但会导致 Windows 侧 Python `subprocess.run(..., text=True)` 触发 `UnicodeDecodeError`；脚本已统一改为捕获原始字节并按 `b"\x00"` 自动区分 UTF-16LE / UTF-8 解码。此外 OS Build 升至 **`26100.9711`**（`>=26100.9278`）已同时满足 Codex MXC 与 Antigravity Windows AppContainer 的系统版本前置条件（待另行评估启用）。
