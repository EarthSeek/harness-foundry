# 项目当前状态与交接台账（Project Status & Handoff Log）

- **最后更新**：2026-12-07
- **当前阶段**：`Stage A/B/C 与 Stage D 首项专题《Windows GUI + WSL2 原生后端可行性研究与验证》已完成` → **待用户审批正式配置方案（方案 A：Antigravity SSH→WSL2 / 方案 B：`Ubuntu-ZCode` 补齐 CLI / 方案 C：Codex 稳守 Windows 原生轨）**
- **当前负责人**：Antigravity（Project Lead）
- **下一接力角色**：用户审阅 [`docs/WINDOWS_GUI_WSL2_BACKEND_STUDY.md`](docs/WINDOWS_GUI_WSL2_BACKEND_STUDY.md) 并决定是否批准实施候选方案 A / B（批准后再执行实机端到端验证并沉淀第 3 项可复用 Skill）
- **宿主机与 Git 状态**：
  - Windows 全局与 Harness 配置（P2-01～P2-16）：全部可逆项已落地验证（含 `PS 7.6.10 LTS MSI`、Git `longpaths`/`quotepath`、`UV_CACHE_DIR=D:\.uv-cache`、`DSH_PERMISSION_MODE=workspace-write` 与 5 处用户级全局 Skills NTFS Junction 联接），详见 [`docs/PHASE2_ROLLOUT_LOG.md`](docs/PHASE2_ROLLOUT_LOG.md)
  - WSL2 公共底座（W-01～W-06）：已在 `Ubuntu-24.04`（`earthseek`）与 `Ubuntu`（26.04）补齐 `rg`/`fd`/`jq`/`sqlite3`/`socat`/`uv 0.13.13`/`.ripgreprc`/Git/`inotify=512` 与 `~/.agents/skills`，并已关闭 `Ubuntu` 26.04 的 `appendWindowsPath`（`/mnt/` 条目 `35→0`，缺失命令查找 `247.84ms→6.67ms` 快 `37.2×`；不动 `Ubuntu-ZCode` 与 `.wslconfig` 稳态配额），详见 [`docs/wsl2-foundation/README.md`](docs/wsl2-foundation/README.md)
  - Claude Code 启动禁令：`严格遵守`（全程未启动 Windows/Linux `claude` 进程）
  - Windows 系统更新：`未执行`（OS 保持 `26100.4652`）
  - 本地 Git 状态：**本地 `main` 分支持续演进（严格仅本地，未创建远程仓库、未推送 GitHub；`.gitignore` 排除 `local-snapshots/`，`.gitattributes` 保护原档与 `.sh` 换行符）**

---

## 1. 阶段里程碑进度

| 阶段 | 任务项 | 状态 | 产物与说明 |
|---|---|---|---|
| **Phase 0** | 项目初始化、原档归档、索引/台账/ADR 与交接单 | `Done` | 4 份原档 SHA-256 一致、R4 无损渲染、轻量架构落地 |
| **Phase 0.5** | Codex 独立审查、快速复核与全部意见闭环 | `Done` | 闭环 B-01、B-02（独立复核通过）、CH-01～05、S-01～03 |
| **Phase 1** | 本机纯被动只读基线清点（Bucket B1） | `Done` | [`docs/BASELINE_SNAPSHOT.md`](docs/BASELINE_SNAPSHOT.md) |
| **Phase 1.5** | 授权后轻量核查（仅 DSH CLI，禁启 Claude） | `Done` | 确认 DSH 运行时 `0.2.2-rc.1`、预设剪枝/压缩启用及 `DSH_PERMISSION_MODE` 默认回落风险 |
| **Phase 2** | Stage A：Windows 全局优化全部 L1/L2（P2-01～P2-14） | `Done` | 14 项全部验证通过并附精确回退手册（[`docs/PHASE2_ROLLOUT_LOG.md`](docs/PHASE2_ROLLOUT_LOG.md)）：含 `PS 7.6.10 LTS MSI`、Git `longpaths`/`quotepath`、`.gitattributes`、同卷 `UV_CACHE_DIR=D:\.uv-cache`（快 `1.52×` 消告警） |
| **Phase 3A/3B** | 本机零 API 成本实证基准与 `7.6.10 MSI` 兼容性闭环验证 | `Done` | [`docs/PHASE3A_EMPIRICAL_REPORT.md`](docs/PHASE3A_EMPIRICAL_REPORT.md)：Codex `elevated` 沙箱 `7.7.0` MSIX `Error 5` → 切 `7.6.10 LTS MSI` 后 **5/5 ExitCode `0`**（含裸 `pwsh.exe` 与沙箱 UTF-8 无损，记录 `ConstrainedLanguage`） |
| **Phase 4** | Stage B：WSL2 公共基础环境优化、双盘 Linux `uv` 与跨 OS 实证 | `Done` | [`docs/wsl2-foundation/README.md`](docs/wsl2-foundation/README.md)、[`ADR-005`](docs/decisions/ADR-005-cross-harness-agent-skills-standard.md)、[`docs/SKILLS.md`](docs/SKILLS.md)：① `Ubuntu-24.04` 与 `Ubuntu` 26.04 公共底座全部落地（W-01～W-06，含 SHA-256 校验 `uv 0.13.13` 与关闭 `Ubuntu` `appendWindowsPath` 实测快 `37.2×`）；② 4,050 文件同语料实测 `ext4` 比 Win NTFS 快 **7.2×/10.3×**、比 `/mnt/d` 9P 快 **42.0×/106.0×**，`bwrap` 仅 `16.93ms`；③ 沉淀并双端实测验证 2 项跨 Harness Skill |
| **Phase 5** | Stage C：六款 Harness 针对性深度优化与跨端 Skills 复用 | `Done` | [`docs/harnesses/README.md`](docs/harnesses/README.md) 及六端档案：DSH 设 `DSH_PERMISSION_MODE=workspace-write` 闭环默认全权限缺口并实证 `resolvePwshPath()` 命中 `7.6.10` MSI；核验 Antigravity `2.35.1`（`hooks.md` 边界）/ Codex `26.1201` / ZCode `4.1.2`（`v2/setting.json`）/ WorkBuddy `5.12.3`（实机目录 `~/.workbuddy/`、148 沙箱规则、`enableModelOptimization=false`）/ Claude 静态前置；免管理员 NTFS Junction 零复制挂载 Skills 覆盖全 6 端 + 双 WSL2 发行版 |
| **Phase 6** | Stage D：Windows/Linux 优势互补、团队多机矩阵与远端 GitHub 发布 | `Active / Ongoing` | 本地 Git 持续演进，远端建仓推送与付费 API 实验（EXP-02/04）待用户按需批准 |

---

## 2. 开放议题与待决策清单（Open Items）

1. **[User-Observed] Claude Code (`2.1.327`) 运行验证**：静态前置已备齐（含 `CLAUDE_CODE_GIT_BASH_PATH=D:\Git\bin\bash.exe`、`.bashrc` 4 行守卫实测 `__git*` 83→0、`idleCompaction: false`），待你本人输入启动密码后亲自观察执行体感。
2. **[Optional / Future] 团队多机兼容性矩阵与远端 GitHub 发布**：后续经你批准后再创建 EarthSeek 远端仓库并推送，同时汇总团队其他 Windows 成员（不同 Win11 Build / 中文用户名 / 代理 / WSL2）的改造实测。
3. **[Optional / Paid-API] Phase 3C 实验（EXP-01C / EXP-02 / EXP-04 / EXP-05）**：日常实战后再视需要挑选真实任务配对，不盲烧额度。

---

## 3. 变更与会话交接日志（Session Log）

### 2026-12-07 — Session 01 ~ 05
- 完成 Phase 0 初始化、Codex 独立审查与快速复核闭环（Phase 0.5）、Phase 1 纯被动清点（[`docs/BASELINE_SNAPSHOT.md`](docs/BASELINE_SNAPSHOT.md)）。

### 2026-12-07 — Session 06（Project Lead: Antigravity — Phase 1.5 & Phase 2）
- 完成 DSH CLI `0.2.2-rc.1` 配置核查及 P2-01～P2-08 核心 L1 项受控落地与验证。

### 2026-12-07 — Session 07（Project Lead: Antigravity — Phase 2 收口 & Phase 3A 实证）
- 核验用户已装 `uv 0.13.13`；在严禁启动 `claude` 前提下完成纯 Git Bash `#81519` 根因复现（83 个 `__git*` → 0，交互态保留 83）并落盘 Claude Code 静态前置（P2-09～P2-11，含 `claude-settings.json.bak` 备份）。
- 完成 Phase 3A 零 API 成本本机实证（[`docs/PHASE3A_EMPIRICAL_REPORT.md`](docs/PHASE3A_EMPIRICAL_REPORT.md)），同步更新 `EVIDENCE_LEDGER.md`、`powershell-7.6-vs-7.7.md`、`codex.md`、`claude-code.md`、`PHASE2_ROLLOUT_LOG.md`。
- **最关键实证突破**：证实本机 Codex `0.174.0-alpha.17` `elevated` 沙箱调用每用户 MSIX `pwsh 7.7.0`（无论别名还是包内路径）均报 `CreateProcessAsUserW failed: 5`，根因为每用户 MSIX ACL × 跨用户 `elevated` 沙箱冲突，而非 PS 7.7 引擎问题。

### 2026-12-07 — Session 08（Project Lead: Antigravity — 团队升级指南与多 Agent 协作体系沉淀）
- 根据用户明确的团队推广目标，新增面向 EarthSeek Windows 成员的两份核心指南：[`docs/TEAM_UPGRADE_GUIDE.md`](docs/TEAM_UPGRADE_GUIDE.md)（一站式自检 → L1/L2/L3/P3 与回退手册）与 [`docs/AGENT_COLLABORATION_SYSTEM.md`](docs/AGENT_COLLABORATION_SYSTEM.md)（高效率、高质量、省 Token 多 Agent 协作体系）。
- 同步更新 `ADR-003`、`docs/windows-global/README.md` 与 `README.md`：将 **`PowerShell 7.6.10 LTS (MSI)`** 明确为团队兼容性首选基线。

### 2026-12-07 — Session 09（Project Lead: Antigravity — 本机切换 `PowerShell 7.6.10 LTS MSI`、闭环复测与本地 Git 基线提交）
- 经用户明确批准，下载并精确校验官方 `PowerShell-7.6.10-win-x64.msi`（112.07 MB，SHA-256 与微软 `winget` 清单一致），按零停机顺序先安装至 `C:\Program Files\PowerShell\7\`（`USE_MU=0`，不动 Windows Update），验通 `7.6.10` 后卸载旧版 `Microsoft.PowerShell 7.7.0.0` MSIX；核验 `Get-Command pwsh -All` 唯一指向 `C:\Program Files\PowerShell\7\pwsh.exe`，ACL 含 `BUILTIN\Users` & `ALL APPLICATION PACKAGES: ReadAndExecute`。
- 完成 Phase 3B 闭环复测（零 API 成本，零 Claude Code 启动）：Codex `0.174.0-alpha.17` `elevated` 沙箱 5 组用例 **5/5 ExitCode `0`**（彻底消除 Error 5，实证裸 `pwsh.exe` PATH 直调与沙箱内 UTF-8 无损读取，并记录 `ConstrainedLanguage` 模式与 DSH 第一优先路径命中）；8 轮冷启基准如实记录 `7.6.10 MSI (.NET 10.0.15)` 中位 `1,240.0 ms`（未快于 `7.7.0 MSIX`），严格恪守 `ADR-003` 反混淆原则。
- 同步更新 `PHASE3A_EMPIRICAL_REPORT.md`、`PHASE2_ROLLOUT_LOG.md`、`BASELINE_SNAPSHOT.md`、`powershell-7.6-vs-7.7.md`、`ADR-003`、`EVIDENCE_LEDGER.md`、`codex.md`、`TEAM_UPGRADE_GUIDE.md`、`ROADMAP.md` 与 `STATUS.md`，并完成全仓脱敏审计与本地 `git init` 根提交 `db1df20`（39 文件，0 远程）。

### 2026-12-07 — Session 10（Project Lead: Antigravity — Stage A 收尾、Agent Skills 规范确立与 Stage B WSL2 公共底座实证）
- **Stage A Windows 全局优化收尾**：落地 P2-13（`git core.longpaths=true`、`core.quotepath=false`、`.gitattributes` 保护 `research/raw/**` 与 `*.sh` LF）与 P2-14（同卷 `UV_CACHE_DIR=D:\.uv-cache`，50 文件实测 `1,732.6ms → 1,136.7ms` 且消除 `Failed to hardlink` 告警）。
- **跨 Harness Agent Skills 战略纳入**：经核查 `agentskills.io` 开放规范、Antigravity 内置 `agy-customizations`、DSH 本地源码 `dsh-skill-filesystem/lib/index.js`（原生发现 `.agents/skills/` 与 `~/.agents/skills/`）及本机 Windows 非管理员 NTFS Junction 实测，确立 [`ADR-005`](docs/decisions/ADR-005-cross-harness-agent-skills-standard.md) 与 [`docs/SKILLS.md`](docs/SKILLS.md)，并实测沉淀 2 项零写入种子 Skill（`windows-agent-preflight` 与 `wsl2-agent-preflight`）。
- **Stage B WSL2 公共基础环境与跨 OS 同语料实证**：体检 3 套发行版（保留 `Ubuntu-ZCode` 与 `.wslconfig` `memory=8GB/swap=32GB` 不动），为 `Ubuntu-24.04`（`earthseek`）与 `Ubuntu`（26.04）补齐 `rg`/`fd`/`jq`/`sqlite3`/`socat`/`.ripgreprc`/Git/`inotify=512`（W-01～W-04）；在 4,050 份同语料上完成 Windows NTFS vs WSL2 `ext4` vs `/mnt/d` 9P 及 `bwrap` / 35 条 `/mnt/` PATH 污染实证（[`docs/wsl2-foundation/README.md`](docs/wsl2-foundation/README.md)），为 Stage C 与 Stage D 双轨互补建立量化底座。

### 2026-12-07 — Session 11（Project Lead: Antigravity — Stage B 收口与 Stage C 六款 Harness 深度专项优化）
- **Stage B 完整收口（W-05～W-06）**：关闭默认 `Ubuntu`（26.04）的 `appendWindowsPath`（`/mnt/` 条目 `35→0`，缺失命令查找 `247.84ms→6.67ms` 快 `37.2×`，跨 OS 串扰归零）；下载并 SHA-256 精确校验官方 Linux 版 `uv 0.13.13`（单包复用免重复下载），同时安装并验通于 `Ubuntu-24.04`（`earthseek`，解决无 `pip`/`ensurepip` 痛点）与 `Ubuntu`（26.04），并同步部署 `~/.agents/skills/wsl2-agent-preflight`。
- **Stage C 六款 Harness 针对性深度审计与加固（严守零 Claude 启动）**：
  - **DSH**：设置 User 级 `DSH_PERMISSION_MODE=workspace-write`（P2-15）堵住未设时回落 `danger-full-access` + `'never'` 审批缺口；实测调用本地 `dsh-pwsh-local` `resolvePwshPath()` 返回 `C:\Program Files\PowerShell\7\pwsh.exe`；实测 Node `fs` 无错穿透 NTFS Junction 解析 `SKILL.md`。
  - **Codex & Antigravity**：核实 Codex 旗舰模型/高思考/`elevated`+`PS 7.6.10`/并发=2/零 `\\wsl.localhost` 混挂健康；核实 Antigravity `2.35.1` 仅挂 1 项懒加载 MCP、无 `GEMINI.md` 双载，并基于内置 `hooks.md` 明确不硬塞破坏原生审批/交互体验的低质量 `PreToolUse` 钩子。
  - **ZCode `4.1.2` & WorkBuddy `5.12.3`**：实机核验 `~/.zcode/v2/setting.json` 已开启 `nativeSearchEnhancementsEnabled`；实机纠正 WorkBuddy `5.12.3` 桌面端运行目录为 `~/.workbuddy/`（148 条文件沙箱规则、`enableModelOptimization=false`、空 `mcp.json`）。
  - **跨 6 端零复制 Skills 挂载（P2-16）**：免管理员 NTFS Junction 覆盖 `.agents\skills`（Codex+DSH）、`.gemini\config\skills`（Antigravity）、`.workbuddy\skills`（WorkBuddy）、`.zcode\skills`（ZCode）、`.claude\skills`（Claude 静态），全部 10 条联接验通。

### 2026-12-07 — Session 12（Project Lead: Antigravity — Stage D：Windows GUI + WSL2 原生后端可行性研究与只读验证）
- 完成 [`docs/WINDOWS_GUI_WSL2_BACKEND_STUDY.md`](docs/WINDOWS_GUI_WSL2_BACKEND_STUDY.md)：基于 `antigravity.google/docs/ssh.md` 与 `sandbox.md` 官方原文、OpenAI Codex / ZCode / CC Switch 官方文档及本机零写入实查（含 `Ubuntu-ZCode` 运行痕迹、`%USERPROFILE%\AI-Usage\sync_usage.py` 与 `\CCSwitch-UsageSync`、三套 WSL2 `sshd` 状态与 Windows `OpenSSH 9.5p1`），完成重点三款（Antigravity / ZCode / Codex）与其余三款的 8 维度核查。
- **核心研判（保护既有隔离环境、零擅自迁移）**：① Antigravity `2.35.1` `Connect over SSH` 仅走 `127.0.0.1` 回环，100% 兼容 `automount=false, interop=false`，且无需升级 Win11 即可解锁 Linux Namespace 沙箱与 `Auto` 模式（方案 A，待批）；② ZCode `4.1.2` 已在 `Ubuntu-ZCode`（无 SSH、无 `automount`）原生跑通并经 `sync_usage.py` 闭环接入 CC Switch，仅建议补装 `rg`/`fd`/`jq`/`sqlite3`（方案 B，待批）；③ Codex Desktop WSL 模式因全局重启切换 + 依赖 `/mnt/c` `automount=true` + `#26149`/`#26766` 91–177s 9P 慢病，建议稳守已 5/5 验通的 Windows 原生轨（方案 C）。
