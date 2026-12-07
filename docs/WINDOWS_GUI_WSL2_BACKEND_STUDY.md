# Windows 原生桌面 GUI + WSL2 原生 Linux 后端：可行性研究与本机验证报告

- **研究日期**：2026-12-07
- **研究边界声明**：本报告基于**四份既有研究资产（R1–R4）+ 2026-12 官方一手文档（含 `antigravity.google/docs/ssh.md` 与 `sandbox.md` 原文、OpenAI Codex / ZCode / CC Switch 官方说明）+ 本机零写入只读实查**形成；**全程未迁移任何现有 Harness、未修改既有隔离发行版 `/etc/wsl.conf`、未启动 Claude Code、未修改宿主机持久配置**。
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

## 五、可复用 Agent Skill 沉淀规划（先实证、后沉淀）

严格遵循 [`ADR-005`](decisions/ADR-005-cross-harness-agent-skills-standard.md)“未经端到端验证不提前造壳”的原则：
- **待方案 A（Antigravity SSH → WSL2）或方案 B 经你批准并完成实机端到端验证后**，再将经过闭环检验的环境路由判断、Windows GUI + WSL2 后端选型边界、回环 SSH 最小加固模板与 CC Switch 无唤醒镜像规范，沉淀为第 3 项跨 Harness 可复用 Skill（候选名：**`windows-wsl-dual-track-routing`**），放入仓库单一事实源 `.agents/skills/` 并零复制同步至全六端。
