# 历史状态与变更交接完整归档（Full `v2.5.0` `STATUS.md` Archive: Host State, Milestones, Open Items & Sessions 01–29）

> 本文件完整无损归档自 `main`（`v2.5.0` `9d37ea0`）时的根目录 [`STATUS.md`](../../STATUS.md) 全文（含旧本机状态摘要、完整里程碑表、开放议题与 Session 01–29 全文），用于在将根 `STATUS.md` 控制在 1 页内的同时确保零历史信息丢失。

---

# 项目当前状态与交接台账（Project Status & Handoff Log）

- **最后更新**：2026-12-21
- **当前阶段**：**`v2.5.0` 已就绪 — 升级「单入口路由 + 分层归档」三大专题中枢（[`docs/TROUBLESHOOTING.md`](../../docs/TROUBLESHOOTING.md) / [`docs/AGENT_RULES_AND_CONSTRAINTS.md`](../../docs/AGENT_RULES_AND_CONSTRAINTS.md) / [`docs/AUTOMATION_AND_STANDARDS.md`](../../docs/AUTOMATION_AND_STANDARDS.md)）、修复 `preflight.ps1` 受限策略读取 `SecurityException` 并沉淀跨 4 端通用实证（`EV-CX01`～`EV-CX04` / `EV-OC01` / `EV-H19`）**
- **当前负责人**：Antigravity（Project Lead）
- **下一接力角色**：用户在 Hyper-V 干净 Win11 快照上直接对 `v2.5.0` 公开版开展真实轻量 Agent 盲测，回收一线交互观察
- **宿主机与 Git 状态**：
  - Windows 全局与 Harness 配置（P2-01～P2-30）：全部可逆项已落地并通过自动化验收（含 `PS 7.6.10 LTS MSI`、`C:\Tools\bin` 镜像 `rg`/`fd`/`uv`/`jq` + `opencode.cmd` 动态包装器、`C:\ProgramData\ripgrep\ripgreprc`、独立 Python/Node 目录与 Machine PATH 盘根清零、全部共享只读目录断继承收口并过负向 `PermissionError` 拒写实测、`UV_CACHE_DIR` 私有隔离、`.wslconfig` 启用 `autoMemoryReclaim=gradual` + `sparseVhd=true`、用户级零唤醒自愈哨兵 `\HarnessFoundry-Sentinel` 以及 4 项实证 Skill 跨 7 端免管理员 NTFS Junction 挂载），详见 [`docs/PHASE2_ROLLOUT_LOG.md`](../../docs/PHASE2_ROLLOUT_LOG.md) 与 [`ADR-008`](../../docs/decisions/ADR-008-declarative-reconciler-and-wsl-architecture.md)
  - WSL2 公共底座与后端（W-01～W-09）：① 强隔离 `Ubuntu` 26.04（`dev` 无 `sudo`、`automount=false, interop=false, appendWindowsPath=false`、屏蔽 `ssh.socket` 仅绑 `127.0.0.1:2224` + `wsl-ssh-proxy`，冷启 `4,977.2 ms`/热连 `462.6 ms`/`SOCKS5_OK`）、`/etc/ripgreprc` 沙箱可见性修复（W-09）及 `pallets/flask` 真实项目默认沙箱全量 `pytest 494 passed in 3.14s` 验收；② 各发行版保持零改动隔离边界与完整 CLI 底座，详见 [`docs/wsl2-foundation/README.md`](../../docs/wsl2-foundation/README.md) & [`docs/WINDOWS_GUI_WSL2_BACKEND_STUDY.md`](../../docs/WINDOWS_GUI_WSL2_BACKEND_STUDY.md)
  - 被动审计边界：遵循通用零副作用原则（不自动拉起交互式付费 CLI、不冷启休眠 WSL、不输出凭据）
  - Windows 系统更新：`已由用户更新至 Win11 24H2 Build 26100.9711`（`>=26100.9278`，WSL `3.0.5.0` / Kernel `6.18.58.1-1`；已满足 Codex MXC 与 Antigravity AppContainer 系统前置，待另行评估）
  - 本地与远端 Git 状态：**本地 `main` 分支已绑定并推送至公开仓库 [`EarthSeek/harness-foundry`](https://github.com/EarthSeek/harness-foundry)**（repo-local 身份 `TaiTaiLe-Boxer`；`.gitignore` 排除 `local-snapshots/`，`.gitattributes` 保护原档与 `.sh` 换行符）

---

## 1. 阶段里程碑进度

| 阶段 | 任务项 | 状态 | 产物与说明 |
|---|---|---|---|
| **Phase 0** | 项目初始化、原档归档、索引/台账/ADR 与交接单 | `Done` | 4 份原档 SHA-256 一致、R4 无损渲染、轻量架构落地 |
| **Phase 0.5** | Codex 独立审查、快速复核与全部意见闭环 | `Done` | 闭环 B-01、B-02（独立复核通过）、CH-01～05、S-01～03 |
| **Phase 1** | 本机纯被动只读基线清点（Bucket B1） | `Done` | [`docs/BASELINE_SNAPSHOT.md`](../../docs/BASELINE_SNAPSHOT.md) |
| **Phase 1.5** | 授权后轻量核查（DSH CLI 配置树） | `Done` | 确认 DSH 运行时 `0.2.2-rc.1`、预设剪枝/压缩启用及 `DSH_PERMISSION_MODE` 默认回落风险 |
| **Phase 2** | Stage A：Windows 全局优化全部 L1/L2（P2-01～P2-14） | `Done` | 14 项全部验证通过并附精确回退手册（[`docs/PHASE2_ROLLOUT_LOG.md`](../../docs/PHASE2_ROLLOUT_LOG.md)）：含 `PS 7.6.10 LTS MSI`、Git `longpaths`/`quotepath`、`.gitattributes`、同卷 `UV_CACHE_DIR=D:\.uv-cache`（快 `1.52×` 消告警） |
| **Phase 3A/3B** | 本机零 API 成本实证基准与 `7.6.10 MSI` 兼容性闭环验证 | `Done` | [`docs/PHASE3A_EMPIRICAL_REPORT.md`](../../docs/PHASE3A_EMPIRICAL_REPORT.md)：Codex `elevated` 沙箱 `7.7.0` MSIX `Error 5` → 切 `7.6.10 LTS MSI` 后 **5/5 ExitCode `0`**（含裸 `pwsh.exe` 与沙箱 UTF-8 无损，记录 `ConstrainedLanguage`） |
| **Phase 4** | Stage B：WSL2 公共基础环境优化、双盘 Linux `uv` 与跨 OS 实证 | `Done` | [`docs/wsl2-foundation/README.md`](../../docs/wsl2-foundation/README.md)、[`ADR-005`](../../docs/decisions/ADR-005-cross-harness-agent-skills-standard.md)、[`docs/SKILLS.md`](../../docs/SKILLS.md)：① `Ubuntu-24.04` 与 `Ubuntu` 26.04 公共底座全部落地（W-01～W-06，含 SHA-256 校验 `uv 0.13.13` 与关闭 `Ubuntu` `appendWindowsPath` 实测快 `37.2×`）；② 4,050 文件同语料实测 `ext4` 比 Win NTFS 快 **7.2×/10.3×**、比 `/mnt/d` 9P 快 **42.0×/106.0×**，`bwrap` 仅 `16.93ms`；③ 沉淀并双端实测验证 2 项跨 Harness Skill |
| **Phase 5** | Stage C：六款 Harness 针对性深度优化与跨端 Skills 复用 | `Done` | [`docs/harnesses/README.md`](../../docs/harnesses/README.md) 及六端档案：DSH 设 `DSH_PERMISSION_MODE=workspace-write` 闭环默认全权限缺口并实证 `resolvePwshPath()` 命中 `7.6.10` MSI；核验 Antigravity `2.35.1`（`hooks.md` 边界）/ Codex `26.1201` / ZCode `4.1.2`（`v2/setting.json`）/ WorkBuddy `5.12.3`（实机目录 `~/.workbuddy/`、148 沙箱规则、`enableModelOptimization=false`）/ Claude 静态前置；免管理员 NTFS Junction 零复制挂载 Skills 覆盖全 6 端 + 双 WSL2 发行版 |
| **Phase 6** | Stage D：Windows/Linux 优势互补、双轨正式方案与实机验收 | `Done (M1)` | 方案 A2+B+C、`pallets/flask` 沙箱 494/494 验收、`/etc/ripgreprc`（W-09）、CC Switch 14/14 步实库入账与 Skill #3 全部闭环 |
| **Phase 7** | Stage E（[`ADR-007`](../../docs/decisions/ADR-007-agent-first-step-embedded-comparisons.md)）：Agent-First 结构 × 步骤内嵌对比 SVG × 真机 A/B Token 实证仓库 | `Done (v1.1.0 Public)` | 清理无关历史缓存陈列与花哨网页；新增 `llms.txt`、单入口引擎 `scripts/audit.py`、`scripts/render_visuals.py`、14 张纯中/纯英对比 SVG（`assets/charts/{zh,en}/`）、2 组真机 Codex (`gpt-6-luna`/`high`) 受控 A/B Token 实测及含中文翻译门禁的 CI 校验；已正式发布至公开仓库 [`EarthSeek/harness-foundry`](https://github.com/EarthSeek/harness-foundry) |

---

## 2. 开放议题与待决策清单（Open Items）

1. **[User-Interactive Verification] 跨 Harness 现场复验**：重启 WorkBuddy 验证 4 个 Skill 自然语言触发；重启 DSH Desktop 验证权限策略与执行体验；在 Codex GUI 允许网络后复验 `gh api repos/cli/cli --jq .full_name` 及沙箱内 `rg/fd/uv/jq` 与拒写边界。
2. **[User-Observed] Claude Code 运行态观察**：静态前置（`CLAUDE_CODE_GIT_BASH_PATH`、`.bashrc` 4 行守卫实测 `__git*` `83→0`、`idleCompaction: false`）已就绪，遵循被动审计不自动拉起交互式 CLI 原则，由使用者在日常会话中按需验证。
3. **[Optional / Future] Win11 `26100.9711` 新沙箱评估（Codex MXC / Antigravity AppContainer）与团队多机矩阵**：系统已达 `26100.9711`，后续可独立评估切换；同时通过 [`EarthSeek/harness-foundry`](https://github.com/EarthSeek/harness-foundry) 汇总多机实测。
4. **[Optional / Paid-API] Phase 3C 实验（EXP-01C / EXP-02 / EXP-04 / EXP-05）**：日常实战后再视需要挑选真实任务配对，不盲烧额度。

---

## 3. 变更与会话交接日志（Session Log）

### 2026-12-07 — Session 01 ~ 05
- 完成 Phase 0 初始化、Codex 独立审查与快速复核闭环（Phase 0.5）、Phase 1 纯被动清点（[`docs/BASELINE_SNAPSHOT.md`](../../docs/BASELINE_SNAPSHOT.md)）。

### 2026-12-07 — Session 06（Project Lead: Antigravity — Phase 1.5 & Phase 2）
- 完成 DSH CLI `0.2.2-rc.1` 配置核查及 P2-01～P2-08 核心 L1 项受控落地与验证。

### 2026-12-07 — Session 07（Project Lead: Antigravity — Phase 2 收口 & Phase 3A 实证）
- 核验 `uv 0.13.13`；以纯 Git Bash 完成 `#81519` 根因复现（83 个 `__git*` → 0，交互态保留 83）并落盘 Claude Code 静态前置（P2-09～P2-11，含 `claude-settings.json.bak` 备份）。
- 完成 Phase 3A 零 API 成本本机实证（[`docs/PHASE3A_EMPIRICAL_REPORT.md`](../../docs/PHASE3A_EMPIRICAL_REPORT.md)），同步更新 `EVIDENCE_LEDGER.md`、`powershell-7.6-vs-7.7.md`、`codex.md`、`claude-code.md`、`PHASE2_ROLLOUT_LOG.md`。
- **最关键实证突破**：证实本机 Codex `0.174.0-alpha.17` `elevated` 沙箱调用每用户 MSIX `pwsh 7.7.0`（无论别名还是包内路径）均报 `CreateProcessAsUserW failed: 5`，根因为每用户 MSIX ACL × 跨用户 `elevated` 沙箱冲突，而非 PS 7.7 引擎问题。

### 2026-12-07 — Session 08（Project Lead: Antigravity — 团队升级指南与多 Agent 协作体系沉淀）
- 根据用户明确的团队推广目标，新增面向 EarthSeek Windows 成员的两份核心指南：[`docs/TEAM_UPGRADE_GUIDE.md`](../../docs/TEAM_UPGRADE_GUIDE.md)（一站式自检 → L1/L2/L3/P3 与回退手册）与 [`docs/AGENT_COLLABORATION_SYSTEM.md`](../../docs/AGENT_COLLABORATION_SYSTEM.md)（高效率、高质量、省 Token 多 Agent 协作体系）。
- 同步更新 `ADR-003`、`docs/windows-global/README.md` 与 `README.md`：将 **`PowerShell 7.6.10 LTS (MSI)`** 明确为团队兼容性首选基线。

### 2026-12-07 — Session 09（Project Lead: Antigravity — 本机切换 `PowerShell 7.6.10 LTS MSI`、闭环复测与本地 Git 基线提交）
- 经用户明确批准，下载并精确校验官方 `PowerShell-7.6.10-win-x64.msi`（112.07 MB，SHA-256 与微软 `winget` 清单一致），按零停机顺序先安装至 `C:\Program Files\PowerShell\7\`（`USE_MU=0`，不动 Windows Update），验通 `7.6.10` 后卸载旧版 `Microsoft.PowerShell 7.7.0.0` MSIX；核验 `Get-Command pwsh -All` 唯一指向 `C:\Program Files\PowerShell\7\pwsh.exe`，ACL 含 `BUILTIN\Users` & `ALL APPLICATION PACKAGES: ReadAndExecute`。
- 完成 Phase 3B 闭环复测（零 API 成本，零 Claude Code 启动）：Codex `0.174.0-alpha.17` `elevated` 沙箱 5 组用例 **5/5 ExitCode `0`**（彻底消除 Error 5，实证裸 `pwsh.exe` PATH 直调与沙箱内 UTF-8 无损读取，并记录 `ConstrainedLanguage` 模式与 DSH 第一优先路径命中）；8 轮冷启基准如实记录 `7.6.10 MSI (.NET 10.0.15)` 中位 `1,240.0 ms`（未快于 `7.7.0 MSIX`），严格恪守 `ADR-003` 反混淆原则。
- 同步更新 `PHASE3A_EMPIRICAL_REPORT.md`、`PHASE2_ROLLOUT_LOG.md`、`BASELINE_SNAPSHOT.md`、`powershell-7.6-vs-7.7.md`、`ADR-003`、`EVIDENCE_LEDGER.md`、`codex.md`、`TEAM_UPGRADE_GUIDE.md`、`ROADMAP.md` 与 `STATUS.md`，并完成全仓脱敏审计与本地 `git init` 根提交 `db1df20`（39 文件，0 远程）。

### 2026-12-07 — Session 10（Project Lead: Antigravity — Stage A 收尾、Agent Skills 规范确立与 Stage B WSL2 公共底座实证）
- **Stage A Windows 全局优化收尾**：落地 P2-13（`git core.longpaths=true`、`core.quotepath=false`、`.gitattributes` 保护 `research/raw/**` 与 `*.sh` LF）与 P2-14（同卷 `UV_CACHE_DIR=D:\.uv-cache`，50 文件实测 `1,732.6ms → 1,136.7ms` 且消除 `Failed to hardlink` 告警）。
- **跨 Harness Agent Skills 战略纳入**：经核查 `agentskills.io` 开放规范、Antigravity 内置 `agy-customizations`、DSH 本地源码 `dsh-skill-filesystem/lib/index.js`（原生发现 `.agents/skills/` 与 `~/.agents/skills/`）及本机 Windows 非管理员 NTFS Junction 实测，确立 [`ADR-005`](../../docs/decisions/ADR-005-cross-harness-agent-skills-standard.md) 与 [`docs/SKILLS.md`](../../docs/SKILLS.md)，并实测沉淀 2 项零写入种子 Skill（`windows-agent-preflight` 与 `wsl2-agent-preflight`）。
- **Stage B WSL2 公共基础环境与跨 OS 同语料实证**：体检 3 套发行版（保留 `Ubuntu-ZCode` 与 `.wslconfig` `memory=8GB/swap=32GB` 不动），为 `Ubuntu-24.04`（`earthseek`）与 `Ubuntu`（26.04）补齐 `rg`/`fd`/`jq`/`sqlite3`/`socat`/`.ripgreprc`/Git/`inotify=512`（W-01～W-04）；在 4,050 份同语料上完成 Windows NTFS vs WSL2 `ext4` vs `/mnt/d` 9P 及 `bwrap` / 35 条 `/mnt/` PATH 污染实证（[`docs/wsl2-foundation/README.md`](../../docs/wsl2-foundation/README.md)），为 Stage C 与 Stage D 双轨互补建立量化底座。

### 2026-12-07 — Session 11（Project Lead: Antigravity — Stage B 收口与 Stage C 六款 Harness 深度专项优化）
- **Stage B 完整收口（W-05～W-06）**：关闭默认 `Ubuntu`（26.04）的 `appendWindowsPath`（`/mnt/` 条目 `35→0`，缺失命令查找 `247.84ms→6.67ms` 快 `37.2×`，跨 OS 串扰归零）；下载并 SHA-256 精确校验官方 Linux 版 `uv 0.13.13`（单包复用免重复下载），同时安装并验通于 `Ubuntu-24.04`（`earthseek`，解决无 `pip`/`ensurepip` 痛点）与 `Ubuntu`（26.04），并同步部署 `~/.agents/skills/wsl2-agent-preflight`。
- **Stage C 六款 Harness 针对性深度审计与加固（严守零 Claude 启动）**：
  - **DSH**：设置 User 级 `DSH_PERMISSION_MODE=workspace-write`（P2-15）堵住未设时回落 `danger-full-access` + `'never'` 审批缺口；实测调用本地 `dsh-pwsh-local` `resolvePwshPath()` 返回 `C:\Program Files\PowerShell\7\pwsh.exe`；实测 Node `fs` 无错穿透 NTFS Junction 解析 `SKILL.md`。
  - **Codex & Antigravity**：核实 Codex 旗舰模型/高思考/`elevated`+`PS 7.6.10`/并发=2/零 `\\wsl.localhost` 混挂健康；核实 Antigravity `2.35.1` 仅挂 1 项懒加载 MCP、无 `GEMINI.md` 双载，并基于内置 `hooks.md` 明确不硬塞破坏原生审批/交互体验的低质量 `PreToolUse` 钩子。
  - **ZCode `4.1.2` & WorkBuddy `5.12.3`**：实机核验 `~/.zcode/v2/setting.json` 已开启 `nativeSearchEnhancementsEnabled`；实机纠正 WorkBuddy `5.12.3` 桌面端运行目录为 `~/.workbuddy/`（148 条文件沙箱规则、`enableModelOptimization=false`、空 `mcp.json`）。
  - **跨 6 端零复制 Skills 挂载（P2-16）**：免管理员 NTFS Junction 覆盖 `.agents\skills`（Codex+DSH）、`.gemini\config\skills`（Antigravity）、`.workbuddy\skills`（WorkBuddy）、`.zcode\skills`（ZCode）、`.claude\skills`（Claude 静态），全部 10 条联接验通。

### 2026-12-07 — Session 12（Project Lead: Antigravity — Stage D：Windows GUI + WSL2 原生后端可行性研究与只读验证）
- 完成 [`docs/WINDOWS_GUI_WSL2_BACKEND_STUDY.md`](../../docs/WINDOWS_GUI_WSL2_BACKEND_STUDY.md)：基于 `antigravity.google/docs/ssh.md` 与 `sandbox.md` 官方原文、OpenAI Codex / ZCode / CC Switch 官方文档及本机零写入实查（含 `Ubuntu-ZCode` 运行痕迹、`%USERPROFILE%\AI-Usage\sync_usage.py` 与 `\CCSwitch-UsageSync`、三套 WSL2 `sshd` 状态与 Windows `OpenSSH 9.5p1`），完成重点三款（Antigravity / ZCode / Codex）与其余三款的 8 维度核查。
- **核心研判（保护既有隔离环境、零擅自迁移）**：① Antigravity `2.35.1` `Connect over SSH` 仅走 `127.0.0.1` 回环，100% 兼容 `automount=false, interop=false`，且无需升级 Win11 即可解锁 Linux Namespace 沙箱与 `Auto` 模式（方案 A，待批）；② ZCode `4.1.2` 已在 `Ubuntu-ZCode`（无 SSH、无 `automount`）原生跑通并经 `sync_usage.py` 闭环接入 CC Switch，仅建议补装 `rg`/`fd`/`jq`/`sqlite3`（方案 B，待批）；③ Codex Desktop WSL 模式因全局重启切换 + 依赖 `/mnt/c` `automount=true` + `#26149`/`#26766` 91–177s 9P 慢病，建议稳守已 5/5 验通的 Windows 原生轨（方案 C）。

### 2026-12-07 — Session 13（Project Lead: Antigravity — 方案 A2 + B + C 实机落地、CC Switch 双轨统计闭环与 Skill #3 沉淀）
- **方案 A2 端到端落地与验收（现有 `Ubuntu` 26.04 + A1 强隔离，不新建发行版）**：新建无 `sudo` 非 root 用户 `dev`（UID `1000`），落盘强隔离 `/etc/wsl.conf`（备份 `.pre-a2.bak`：`automount=false, interop=false, appendWindowsPath=false`），修复 Ubuntu 26.04 `ssh.socket` 覆盖端口陷阱（`disable + mask ssh.socket`，`ss -tln` 确认仅监听 `127.0.0.1:2224` + `AllowTcpForwarding yes`），部署 `/usr/local/bin/wsl-ssh-proxy` + Windows `%USERPROFILE%\.ssh\config`（`Host wsl-ubuntu26` + 独立 ed25519 密钥 + ACL 锁定）解决 WSL2 空闲停机冷启问题；实测 `Stopped` 态冷启 SSH `4,977.2 ms`（带 `ANTIGRAVITY_RESOLVING_ENVIRONMENT=1`）、热连 `462.6 ms`、`ssh -L` 与 Antigravity 真实命令 `ssh -T -D` SOCKS5 均通过（`SOCKS5_OK`），且非 root `bwrap 0.11.1` 与 `unshare --user` 双通过。
- **方案 B & C 验收**：`Ubuntu-ZCode` 仅增装 `rg`/`fd`/`jq`/`sqlite3`/`.ripgreprc`/Git（W-08），`/etc/wsl.conf` 与 `.zcode/` 零改动，`model_usage = 2,483` 行完好；Codex Desktop 完整保留于 Windows 原生轨；`Ubuntu-24.04` 100% 未触碰。
- **CC Switch `4.0.48` Antigravity 双轨统计兼容闭环（P2-18）**：一手查证 `farion1231/cc-switch` 上游 `agy.rs` / `native_models.rs` 与本机 `cc-switch.exe` / `Antigravity\resources\app.asar`，通过独立镜像 `%USERPROFILE%\AI-Usage\Agy-WSL` + 免管理员 Junction `%USERPROFILE%\.gemini\antigravity-acp`（零触碰本机 `.gemini\antigravity`、`.gemini\antigravity-ide`、`.gemini\antigravity-cli`）+ 扩展 `sync_usage.py`（已备份 `sync_usage.py.bak`，WSL 内 `sqlite3.backup()` + `PRAGMA journal_mode=DELETE` WAL 折叠快照 + 停机零唤醒守卫），隔离 WAL 自测与生产运行态/停机态双通过。
- **Skill #3 沉淀与全量同步**：沉淀 [`.agents/skills/windows-wsl-dual-track-routing/SKILL.md`](../../.agents/skills/windows-wsl-dual-track-routing/SKILL.md) 并零复制挂载至全部 5 处 Windows 全局目录与 `Ubuntu` 26.04；同步更新 `WINDOWS_GUI_WSL2_BACKEND_STUDY.md`、`wsl2-foundation/README.md`、`PHASE2_ROLLOUT_LOG.md`、`SKILLS.md`、`EVIDENCE_LEDGER.md`、`harnesses/{antigravity,zcode,codex}.md`、`README.md` 与 `STATUS.md`。

### 2026-12-08 — Session 14（Project Lead: Antigravity — 真实 `pallets/flask` 验收、`/etc/ripgreprc` 沙箱修复与 CC Switch 14/14 步实库入账闭环）
- **真实项目端到端验收（`wsl-ubuntu26` `/home/dev/projects/wsl2-acceptance-test`）**：用户在 Antigravity `(SSH: wsl-ubuntu26)` 对 `pallets/flask`（`3.2.0.dev`）完成真实开发测试——默认 Linux Namespace 沙箱在未升级 Win11（`26100.4652`）下真实生效（拦截外网 DNS、隐藏宿主 `conversations/`），`fd`/`rg` `0.02–0.03s`、`uv venv` `0.21s`、`uv sync` 安装 14 包 `37ms`、默认沙箱内全量 `pytest` **`494 passed in 3.14s`**。
- **Linux 沙箱挂载边界修复（W-09）**：实测发现 Antigravity 沙箱对 `$HOME` 使用选择性 `tmpfs`，不挂载 `~/.ripgreprc`（导致 `rg` 报 `os error 2`）与 Skill 附属 `scripts/`；已在 `Ubuntu` 26.04 新增只读 `/etc/ripgreprc`（`0644`）并更新 `/etc/profile.d/earthseek-agent-env.sh` 与 `/home/dev/.bashrc`，经 `--tmpfs /home/dev` 沙箱模拟实测 `RC=0`、`SANDBOX_RG_ERR=False`、`SANDBOX_MAX_COLUMNS_ACTIVE=True`。
- **CC Switch `4.0.48` 双轨统计实库入账闭环（P2-18 修正）**：实证定时任务 `\CCSwitch-UsageSync` 停机零唤醒并在测试后自动同步 `transcripts=1 dbs=1`；查明 Windows 下 `.gemini\antigravity-acp` 为 NTFS Junction（`0x410`）时会被 CC Switch 静默跳过，改为**真实目录（`0x10`）**（反向联接 `AI-Usage\Agy-WSL → .gemini\antigravity-acp`）并调整 `sync_usage.py` 后，CC Switch 立即自动扫描入库（`session_log_sync` `37→38`，`v5:...:1212416:0:0`），精确入账远端全部 **`14/14` 步**（`gemini-4-neon-high`，`62,304 in / 19,050 out / 470,008 cache_read`），本机 `.gemini\antigravity` 零触碰。
- **文档与 Skill #3 迭代**：同步更新 Skill #3（并刷新 `Ubuntu` 26.04 副本）及 `WINDOWS_GUI_WSL2_BACKEND_STUDY.md`、`wsl2-foundation/README.md`、`PHASE2_ROLLOUT_LOG.md`、`harnesses/antigravity.md`、`EVIDENCE_LEDGER.md`、`STATUS.md`。

### 2026-12-08 — Session 15（Project Lead: Antigravity — `v0.4.0` 平台化升级 M1+M2：对比测试套件、可视化分析看板与 CI/Pages 流水线）
- **架构与治理升级**：新增 [`ADR-006`](../../docs/decisions/ADR-006-empirical-benchmark-analytics-repository.md)，明确从“纯文档 + Skills”升级为 5 层“可复现对比测试 × 结构化脱敏数据 × 零后端可视化分析看板 × CI 持续迭代 × Skills 可执行入口”的成熟 GitHub 仓库；新增 `LICENSE`（MIT）、`CONTRIBUTING.md`、`CHANGELOG.md` 并同步 `README.md` 与 `ROADMAP.md`。
- **契约与纯标准库基准套件**：新增 3 套 Draft 2020-12 JSON Schema（`schemas/`）与 4 个纯标准库 Python 3.10+ 脚本（`bench/`）：`run_tier0_env_bench.py`、`extract_tier1_telemetry.py`、`build_site_data.py`、`validate_repo.py`。
- **实跑数据入库**：沉淀历史实测 `2026-12-07_win11-26100-4652_historical-audit.json`、六端兼容矩阵与纵向时间线，并现场实跑产出首份 4,000 文件确定性合成语料基准 `2026-12-08_win11-26100-4652-20ac0f_std-corpus.json`（`fd` `3.84×`、`rg` `27.57×`、`/bin/bash` `2.40 ms` vs `pwsh` `1,800.89 ms`）与 CC Switch 零 PII Tier 1 遥测 `2026-12-08_flask-wsl2-acceptance.json`（`14` 步、`\$0.5432`、`494/494 pytest`）。
- **纯静态零构建可视化看板与 CI 门禁**：落地 `site/{index.html,styles.css,app.js}` + 自动生成的 `site/data/bundle.{json,js}`（离线 `file://` 双击与 GitHub Pages 双模直开，支持暗/亮切换、对数/线性刻度、数据集切换、六端兼容实时筛选与真实计费 Token/TTFT 图表）；落地 `.github/workflows/{ci,pages}.yml` 与 Issue/PR 表单；运行 `bench/validate_repo.py` 全绿并完成可视化渲染验收。

### 2026-12-08 — Session 16（Project Lead: Antigravity — `v0.5.0` 多语言国际化、全六端同等深度补齐与一键自查提示词）
- **多语言国际化（可扩展架构）**：新增 `site/i18n.js`（默认支持 `简体中文 / English` 顶部实时切换并预留日/韩等主流语言扩展槽）及完整英文入口 [`README.en.md`](../../README.en.md)（与 [`README.md`](../../README.md) 顶部互链）。
- **全六端同等深度补齐（重点强化 DSH / WorkBuddy / Codex）**：新增 19 项双语结构化优先级优化清单（[`data/playbooks/optimization-playbooks.json`](../../data/playbooks/optimization-playbooks.json)）与独立双语提示词文档 [`docs/AGENT_SELF_AUDIT_PROMPT.md`](../../docs/AGENT_SELF_AUDIT_PROMPT.md)（原 `v0.5.0` 的非对照历史观测缓存数据与花哨单页看板已于 `v1.0.0` 按 [`ADR-007`](../../docs/decisions/ADR-007-agent-first-step-embedded-comparisons.md) 清理并升级为严格「优化前 vs 优化后」真机对比体系）。
- **远端规划记账**：历史草案原拟名 `windows-agent-optimization`，现已于 `v1.1.0` 正式定名并发布为公开仓库 **[`EarthSeek/harness-foundry`](https://github.com/EarthSeek/harness-foundry)**（MIT 协议）。

### 2026-12-08 — Session 17（Project Lead: Antigravity — `v1.0.0` 高 Star Agent-First 架构重构、步骤内嵌纯双语对比图与 2 组真机 Codex A/B Token 实测）
- **核心架构纠偏（[`ADR-007`](../../docs/decisions/ADR-007-agent-first-step-embedded-comparisons.md)）**：彻底删除无对照价值的历史缓存陈列数据（`six-harness-observational-profile.json`、`extract_multi_harness_profile.py`）及臃肿花哨的独立前端网页（`site/`、`build_site_data.py`、`pages.yml`），转向高 Star Agent-First 仓库形态：根 [`llms.txt`](../../llms.txt) + 100% 纯净中文 [`README.md`](../../README.md) / 纯英文 [`README.en.md`](../../README.en.md) + 零依赖单入口脚本 [`scripts/audit.py`](../../scripts/audit.py)（支持 `--phase baseline / step / summary`、自动识别六款 Harness、零唤醒保护休眠 WSL2 盘，每完成一步当场输出该步前后对比表/条形图/SVG，收尾输出极简离线 HTML 总结报告）。
- **2 组真机 Codex（`gpt-6-luna` / `high`，真实 Windows `elevated` 沙箱，4/4 外部 `unittest` 通过）受控 A/B 实测（[`data/comparisons/codex-ab-token-runs.json`](../../data/comparisons/codex-ab-token-runs.json)）**：
  - **重大副产品发现**：实机抓包发现 WinGet 每用户目录 `%LOCALAPPDATA%\Microsoft\WinGet\Packages\` 下的 `rg`/`fd` 与 `%USERPROFILE%\.ripgreprc` 对 Codex `elevated` 沙箱账户不可读，直接导致沙箱内 `rg` 失败回退 `git grep` 倾倒 `752.5 KB` 压缩 JS 进上下文；已同步写入 `scripts/audit.py` 自动检测、`WIN-L1-01` 清单、`EV-T11` 证据台账与 preflight Skill。
  - **AB-01（默认环境 → 沙箱可读 `rg`/`fd` + `.ripgreprc` + 5 行守则）**：耗时 `110.0s → 76.4s`（`-30.6%`）、新增输入 Token `32,905 → 16,948`（`-48.5%`）、缓存读 `-36.7%`、输出 `-15.6%`、Shell 输出噪音 `758.9 KB → 5.0 KB`（`-99.3%`）。
  - **AB-02（均装沙箱可读 `rg`/`fd`，对比 380 行过时 `AGENTS.md` + 无截断 vs 5 行防毒化规则 + `.ripgreprc`）**：耗时 `110.7s → 76.5s`（`-30.9%`）、新增输入 Token `43,784 → 16,129`（`-63.2%`）、总输入 `-64.5%`、输出 `-56.4%`（推理 Token `630 → 68`，`-89.2%`）、Shell 噪音 `759.6 KB → 3.0 KB`（`-99.6%`）。
- **步骤内嵌纯双语 SVG 与中文门禁**：生成 `assets/charts/zh/*.svg` 与 `assets/charts/en/*.svg` 各 7 张（1:1 对应、排版防重叠），并在 [`bench/validate_repo.py`](../../bench/validate_repo.py) 落地中文未翻译英文 UI 字段自动拦截门禁（`zh_leak_hits=0`）。

### 2026-12-08 — Session 18（Project Lead: Antigravity — `v1.0.1` Antigravity `2.38.0` SSH 升级超时与 `wslrelay` OAuth 端口撞车根治 + 远程三项外部能力真实调用验收）
- **升级超时与插件转圈根治（[`scripts/wsl_agy_prewarm.py`](../../scripts/wsl_agy_prewarm.py)）**：定位 Antigravity `2.35.1 → 2.38.0` 后连 `wsl-ubuntu26` 超时及 `gdrive`/`gdocs` Marketplace 无限转圈的共同根因为 `storage.googleapis.com` 单流限速 `0.09 MiB/s`（`230.7 MiB` 服务端与 `39.3/40.3 MiB` `plugin_bin/` 摘要二进制被拖死并占锁 `install.lock.d`）；通过多线程 `Range` 并行预热（最高 `2.97 MiB/s` 提速 **33×**、完整 ELF & `binaries.json` SHA-256 校验）彻底恢复并沉淀为通用预热工具。
- **WSL2 `localhostForwarding` 与 SSH OAuth Relay 端口撞车永久根治（P2-20）**：实证抓包证实 `wslrelay.exe` 抢占 Linux `language_server` 绑定的 OAuth 回调端口（`127.0.0.1:42719`）致 `listen EADDRINUSE`；经用户授权于 `%USERPROFILE%\.wslconfig` 永久设置 `localhostForwarding=false`（备份 `.wslconfig.pre-oauth-relay.bak`），复测 `ProxyCommand` 冷启 `7,322 ms`、`WIN_PORT_2224_HIJACKED=NO`。
- **远程工作区三项外部能力真实调用验收（[`EV-H17`](../../research/EVIDENCE_LEDGER.md)）**：确认 SSH 远程不自动继承 Windows 插件/OAuth，通过官方 Marketplace + SSH OAuth Relay 在 `(SSH: wsl-ubuntu26)` 实测验通 **Notion MCP**（`notion-get-self` `~18 s`）、**Google Drive / Docs**（双插件 OAuth2 就绪、Linux 沙箱内 `gdocs --version` `~3 s`、`gdrive readonly recent` `~4 s` 穿透沙箱抵达上游 API 并记录共享项目 `1071006060591` 偶发 `403 RATE_LIMIT_EXCEEDED` 重试要点）与**原生联网搜索 `search_web`**（`~6 s` 穿透终端沙箱）；同步更新 Skill #3（含 `Ubuntu` 26.04 副本）与全仓台账。

### 2026-12-18 — Session 19（Project Lead: Antigravity — 跨 Harness 工具链复核、WorkBuddy P0-1 修复与 Skill #4 沉淀）
- **Phase 0 只读复核与实证纠偏**：输出 Antigravity Windows Native 身份头并完成全端差异核验——修正 Antigravity 当前 Windows `run_command` 实为 `PowerShell 7.6.10 Core`（非 PS 5.1）；确认 DSH Desktop 真实 `$DSH_HOME` 为 `%APPDATA%\dsh-desktop\harness\`（与 `~/.dsh` 不同）；实测 Antigravity Windows 侧 `gh api repos/cli/cli --jq .full_name` 返回 `cli/cli`（exit 0，P0-6 通过）；确认仓库基线无漂移、ZCode 保持 `未验证`。
- **Phase 1 已批准唯一路径项（P0-1）**：先完整备份 `%USERPROFILE%\.workbuddy\settings.json`，随后仅移除 `skillOverrides` 中导致三件套被隐藏的 3 个键并验证其余 JSON 键/值 100% 语义等价，等待用户重启 WorkBuddy 完成自然语言触发验收。
- **Phase 2 Skill 与文档沉淀（未提交，待用户确认 Git 身份）**：
  - 升级 [`windows-agent-preflight`](../../.agents/skills/windows-agent-preflight/SKILL.md) 至 `v1.1`（解决 P1-5：非仓库目录自包含、双口径输出宿主 PATH vs 注册表 PATH、`ConstrainedLanguage` 兼容与 `-Format kv`、精确限定 `wsl -l -v` 禁令边界）；
  - 新增第 4 个跨 Harness Skill [`windows-agent-toolchain-remediation`](../../.agents/skills/windows-agent-toolchain-remediation/SKILL.md)（含零写入 `ConstrainedLanguage` 行式 `k=v` 审计脚本 `scripts/audit.ps1`、强制 `-Approve` 且先备份后写入的 `scripts/apply.ps1` 及满足 P0-5 的 [`references/cross-harness-security-boundaries.md`](../../.agents/skills/windows-agent-toolchain-remediation/references/cross-harness-security-boundaries.md)），并通过免管理员 NTFS Junction 零复制挂载至 5 处用户全局目录；
  - 同步更新 `docs/SKILLS.md`、`STATUS.md`、`CHANGELOG.md` 并通过 `bench/validate_repo.py` 全项门禁校验（零 PII、零断链）。

### 2026-12-19 — Session 20（Project Lead: Antigravity — Antigravity `2.42.0` 二次升级超时根治、预热器架构升级与 Win11 `26100.9711` 实证沉淀）
- **根因定位与二次复发闭环**：用户更新 Windows 至 `26100.9711`（`WSL 3.0.5.0`）同期 Antigravity 自动升至 `2.42.0.0`，`wsl-ubuntu26` 再次报 `CONNECTION_FAILED: Timed out`。实证 SSH 本身 `598 ms` 正常，阻塞点为远端单流拉取膨胀至 **`267.52 MiB`** 的 `2.42.0` `language_server-linux-x64` 两次均撞上 `15 分钟` 硬超时（`REMOTE_UPLOAD_TIMEOUT_SEC = 15 * 60`）。
- **工具升级与实机验通**：发现 `2.42.0` `app.asar` 改为经 `DEFAULT_UPDATER_BASE_URL/releases` 动态解析 `execution_id`，且 `WSL 3.0.5` 新增非致命 UTF-16LE `stderr` 嵌套虚拟化探测警告会触发 Python `text=True` 解码崩溃；升级 [`scripts/wsl_agy_prewarm.py`](../../scripts/wsl_agy_prewarm.py) 兼容双模式、幂等跳过与原始字节 UTF-16LE 解码，20 路分片 `172.7 s`（`1.55 MiB/s`）完成 `2.42.0` 服务端部署并验证 `dev:dev 755`、`LDD_MISSING=0`、`gdrive/gdocs` SHA-256 与 `ssh -T -D` SOCKS5（`1,319.5 ms`）。同步升级 [`windows-wsl-dual-track-routing`](../../.agents/skills/windows-wsl-dual-track-routing/SKILL.md) 至 `v1.1`（含 `Ubuntu` 26.04 副本）及 `WINDOWS_GUI_WSL2_BACKEND_STUDY.md`、`EV-H17`、`SKILLS.md`、`CHANGELOG.md`。

### 2026-12-19 — Session 21（Project Lead: Antigravity — 方向 1～8 全部落地验收与公开仓库 `EarthSeek/harness-foundry` 发布）
- **P0-3B + P0-4A 单次 UAC 闭环**：隔离 `D:\Scripts\` 3 处坏 venv stub 使 `uv python list` 警告归零；安装独立 `Python 3.14.10` + `pip 26.3.1` 至 `D:\Python314\current` 根治 `D:` 盘根 `sys.prefix` 缺陷（跨盘双目录 `RC=0`）；WinGet 装 `jq 1.8.2` 并经单次 UAC 镜像 `rg`/`fd`/`uv`/`jq` 至 `C:\Tools\bin`（保留 WinGet 原包）、建 `C:\ProgramData\ripgrep\ripgreprc`、授予 `Users` + `CodexSandboxUsers` `RX`、更新 Machine/User PATH 与 `RIPGREP_CONFIG_PATH`，`ConstrainedLanguage` 下 `audit.ps1` 全项验通。
- **DSH 权限与钩子延迟测量**：实测外部 `cmd /c → python` 钩子进程拉起延迟（纯 Python `p50=103.8 ms / p95=188.0 ms`，经 `cmd /c` `p50=263.5 ms / p95=292.7 ms`），验证 DSH 权限策略与 `DSH_PERMISSION_MODE=workspace-write` 边界。
- **公开仓库发布**：完成仓内链接改名为 [`EarthSeek/harness-foundry`](https://github.com/EarthSeek/harness-foundry)，经 `bench/validate_repo.py` 全绿门禁后以 repo-local 身份 `TaiTaiLe-Boxer` 提交并推送至 `main`。

### 2026-12-20 — Session 22（Project Lead: Antigravity — `v2.0.0` 第一性原理安全加固、声明式期望状态收敛与零唤醒自愈哨兵）
- **跨端独立审计闭环（OpenCode R-01～R-09 + WorkBuddy OPT-1～OPT-5 + [`ADR-008`](../../docs/decisions/ADR-008-declarative-reconciler-and-wsl-architecture.md)）**：
  - **ACL 叠加写权彻底根治（A1）**：先 `icacls /save` 备份，随后对 `C:\Tools`、`C:\ProgramData\ripgrep`、`D:\Python314`、`D:\Git`、`D:\Tools\node24` 按 `C:\Program Files\` 模板执行 `/inheritance:r` + 显式 `SYSTEM/Admins:F`、`Users/CodexSandboxUsers/ALL APPLICATION PACKAGES/ALL RESTRICTED APPLICATION PACKAGES:RX`（彻底清除继承的 `Authenticated Users:(M)/(F)` 与孤儿 SID）；对 `D:\.uv-cache` 收口为仅桌面用户 + SYSTEM/Admins 私有读写；实测 5/5 只读目录**负向非提权写探测全部返回 `PermissionError_AccessDenied`**，且 `D:\.uv-cache` 保持桌面用户可写。
  - **盘根 PATH 彻底清零（A2 + A3）**：安全复制运行中 ZCode 锁定的 `D:\node.exe` 并整组迁移 `npm/npx/corepack/node_modules` 至加固的 `D:\Tools\node24`，将 Machine PATH 中的 `D:\` 替换为 `D:\Tools\node24`（完整保留 `D:\python*.exe` 保护计划任务与 `gate.cmd`）；归档 14 项 `D:\` 非运行安装包至 `D:\SoftwareInstallers\`（带回滚脚本）；新建版本自适配 `C:\Tools\bin\opencode.cmd`（实测 `opencode v2.5.1` `RC=0`）。
  - **任务与内存治理（B1 + B2）**：4 项既有用户计划任务全部 XML + SHA-256 备份并保持 `Ready`；`.wslconfig` 备份后启用 `autoMemoryReclaim=gradual` 与 `sparseVhd=true`（零冷启运行中发行版）。
  - **第一性原理自动化（C1 + C2 + C3 + C4）**：① 落地 [`spec/desired-state.json`](../../spec/desired-state.json) + [`scripts/reconcile.py`](../../scripts/reconcile.py)（实测 `--mode verify --strict` **`drift_count=0`、5/5 负向拒写通过、12/12 工具 `RC=0`**）；② 部署零唤醒自愈哨兵 [`scripts/sentinel.py`](../../scripts/sentinel.py) 与计划任务 `\HarnessFoundry-Sentinel`；③ 沉淀自定义 PreToolUse 钩子进程内早退快路径通用模式（将非触发目录调用延迟由 `~263 ms` 压至 `<1 ms`）；④ 完成 Antigravity `2.42` 原生 `--wsl-distro` 与 Codex `0.179` MXC 隔离评测并定稿 `ADR-008`；⑤ 升级 `windows-agent-toolchain-remediation` 至 `v2.0`（新增非管理员写权检测与断继承模板）并推送 `v2.0.0` 至 `EarthSeek/harness-foundry`。

### 2026-12-20 — Session 23（Project Lead: Antigravity — `v2.0.1` / `v2.0.2` 补齐 OpenCode 第七端、公开仓库普适化去个人化与双 OS CI 闭环）
- **补齐 OpenCode 第七款 Harness（全仓库 6 端 → 7 端一等覆盖）**：新增 [`docs/harnesses/opencode.md`](../../docs/harnesses/opencode.md)、[`EV-H18`](../../research/EVIDENCE_LEDGER.md)、`data/compatibility/harnesses-matrix.json` 的 `opencode` 条目与 `data/playbooks/optimization-playbooks.json` 的 `OC-L1-01`（总计 20 项）；同步接入 `scripts/audit.py`、`scripts/reconcile.py`、`spec/desired-state.json`、`llms.txt`、`README.md`、`README.en.md`、`docs/harnesses/README.md`、`docs/AGENT_SELF_AUDIT_PROMPT.md` 及 `windows-agent-preflight/SKILL.md`。
- **彻底去本机硬编码与去个人化（公开开源标准）**：将 `spec/desired-state.json`、`scripts/reconcile.py` 与 `scripts/sentinel.py` 升级为 `auto:*` 路径与 SSH/WSL 自动发现模式；剥离私有自定义插件检查及单机特定启动限制，替换为通用的 `dsh_hygiene` 与被动审计不自动拉起交互式付费 CLI 原则。
- **跨平台标准库测试与双 OS 绿灯 CI**：新增 [`tests/test_harness_foundry.py`](../../tests/test_harness_foundry.py) 单元测试套件（含公开仓库防私有泄露回归门禁）；升级 [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml) 为 `ubuntu-latest` + `windows-latest`（`actions/checkout@v7` + `setup-python@v7`，含真实 `ConstrainedLanguage` 实跑 `preflight.ps1` 与 `audit.ps1`）双 OS 零警告绿灯持续集成。

### 2026-12-20 — Session 24（Project Lead: Antigravity — 闭环独立 Codex 终审全部仓库发现 `v2.1.0`）
- **独立终审受理与全量仓库修复（闭环 B1/B2/H3–H8/M1–M5/N1–N3）**：
  - **B1（哨兵默认只读零唤醒）**：重构 [`scripts/sentinel.py`](../../scripts/sentinel.py) 默认 `--once` 为严格只读零写入/零唤醒 `dry_run_readonly`；主动写状态/预热/回收均需显式 opt-in；校验 `wsl.exe` 与 `tasklist.exe` 退出码；修复 SSH 注释解析与任务注册前备份；[`scripts/wsl_agy_prewarm.py`](../../scripts/wsl_agy_prewarm.py) 新增 GCS `x-goog-hash` MD5 校验、SHA-256 校验与 `.prev` 备份。
  - **B2（A/B 评测隔离）**：重构 [`bench/run_codex_ab_bench.py`](../../bench/run_codex_ab_bench.py) 绝不在宿主执行被测代理可写的测试文件，改为 `evaluate_patch_isolated()`（校验 `git status` 防篡改、仅拷贝目标源文件至无凭据黄金 `python -I -m unittest` 隔离目录、校验退出码/回合完成/推理 Token）；加固 `bench/validate_repo.py` 质量门禁真值校验。
  - **H3–H7（收敛器、审计器、修复器与分节 `.wslconfig`）**：`reconcile.py` 修复绝对路径调用（消除 `WinError 2`）、排他随机拒写探针（区分 `WinError 112` 与权限拒绝）、`(DENY)`/SID 解析、`--strict` 纳入 `uv` 缓存状态与分节 INI 更新回读；`audit.ps1` 修复旧 `$LASTEXITCODE` 继承与取消 `LEN_` 回退；`apply.ps1` 强制 WinGet 包前缀验证、变更前 ACL 备份、逐条 `icacls` 退出码校验与脱敏输出；`audit.py` 新增 `--stdout-only`、修复 Step 6 回退徽章与 `wsl.exe` 失败未知态。
  - **H8 / M1–M5 / N1–N3（数据溯源、图表重绘与 CI 升级）**：按原始实证报告对齐 `step-before-after.json`（修正 Codex `elevated` `0/2→5/5`、`4,051` 文件检索、`P2-14` 同卷 `uv` 缓存、`4,050` 文件 `9P→ext4`）并重绘 14 张中英 SVG；修正 `OC-L1-01` JSONC 安全探测、ZCode `static-only` 矩阵口径与 PS 5.1 拆分命令；扩展 [`tests/test_harness_foundry.py`](../../tests/test_harness_foundry.py) 至 26 项反例回归单测，升级 `.github/workflows/ci.yml` 覆盖 Python `3.10 + 3.12`、Draft 2020-12 `jsonschema` 实测与 3 条上手命令冒烟。
  - **宿主机受控收口（经用户明确授权）**：`.wslconfig` 备份后分节纠偏（`autoMemoryReclaim=gradual` / `sparseVhd=true` 迁至 `[experimental]`）、同步更新 `\HarnessFoundry-Sentinel` 计划任务显式 opt-in 参数、本机共享 Python 树非管理员写权对象经单次 UAC `/reset` 由 `512 → 0`（含 ACL 备份与回滚脚本），并将本地审查原文归档至 `.gitignore` 忽略目录避免隐私外泄。

### 2026-12-21 — Session 25（Project Lead: Antigravity — `v2.2.0` 深度对抗自检与复审 15 项残余全面闭环）
- **B2 决定性突破（OS 内核沙箱 + 双正例端到端验通）**：[`bench/run_codex_ab_bench.py`](../../bench/run_codex_ab_bench.py) 新增 `-t .` 修复 `python -I` 发现路径、引入不可变夹具基线清单（`base_commit_oid` + 全文件 SHA-256 拦截代理 `git commit`/重命名/增删文件），并实现纯标准库 **Windows 零能力 AppContainer + Kill-on-Close JobObject** 与 Linux `bwrap` 隔离执行器（默认 Fail-Closed）；实机验证 AB-01 与 AB-02 有效补丁在真实 Windows AppContainer 内双通过，且恶意载荷对 `%USERPROFILE%` 读取、只读目录写入与 `1.1.1.1:80` 外联均被内核拦截；[`bench/validate_repo.py`](../../bench/validate_repo.py) 封堵冲突门禁字段与 `trial_valid=false` / `tamper_detected=true` 漏检。
- **B1 / M1 / M4 / M5（真零写入 AuditHook + 共享基础层）**：新增 [`scripts/hf_common.py`](../../scripts/hf_common.py) 统一字符串感知 JSONC 注释剥离（保留 `https://`）、脱敏、ACL 与 Win32 所有者/`WRITE_DAC` 检测；全入口首行设 `sys.dont_write_bytecode = True`、`reconcile.py --backup-dir` 延迟求值，实测 3 条上手命令在 `sys.addaudithook` 拦截下 `blocked=[]`；修复 `sentinel.py` 制表符注释/主机优选/观察与预热版本分离/脱敏，修复 `wsl_agy_prewarm.py` 同长度校验远端摘要、先时间戳备份再 `pkill` 与插件暂存校验。
- **H1/H3/H4/H6/H7/H8/N1/N3（全量收口与自动化门禁）**：`reconcile.py` 新增 NTFS Owner SID 与非管理员 `WRITE_DAC` 实测、`uv_cache` 所有者感知隔离状态、`WinError 19` 剔除、`(D)`/`(IO)` ACL 修复及 `--strict-unverified`；`audit.ps1` 拆分 `UV_CACHE_ACCESS_DENIED`；`apply.ps1` 将 ACL 快照前置至首个文件写入前并生成本地回滚脚本；`audit.py` 修复 WSL 短输出解析与 Step 6 静态项剥离/范围变更徽章；新增两份 comparisons Draft 2020-12 Schema，在 `validate_repo.py` 与双 OS CI 强制校验数值回指、14 张 SVG 内存重渲染字节一致与 `sys.addaudithook` 零写入；全套 36 项单测与 E2E 测试全绿（其中 32 项纯内存单测 0 写 0 子进程）。
- **宿主机受控收口（经用户批准 `1 + 2 + 3`）**：先备份 ACL/所有权与回滚脚本，随后经单次 UAC 将共享 Python 树全部 2,132 个对象（含 2 条联接）所有权收口至 `BUILTIN\Administrators`，实测 5/5 受保护根与 Python 全树 `2,132/2,132` 对象 `CreateFileW(WRITE_DAC)` 均返回 `Error 5`（`owner_matches_process=0/2,132`），`reconcile.py --mode verify --strict` 返回 `drift_count=0`、`5/5 write_dac_refused=true`、`11/11 工具 rc=0`、`exit 0`；同时同步对齐本机私有钩子桥接的物理路径（`fs.realpathSync`）与 6 层深度语义并通过真实 NTFS 联接 10/10 等价测试。

### 2026-12-21 — Session 26（Project Lead: Antigravity — `v2.3.0` 独立审视收口、零跳过双 OS 沙箱 CI 与外部用户采用体验全面升级）
- **高价值工程与安全缺陷精准闭环（拒绝过度工程化）**：
  - **B2**：强制校验 Win32 `CreateJobObjectW` / `SetInformationJobObject` / `AssignProcessToJobObject` 返回值（失败立即终止子进程并 fail-closed）；Linux `bwrap` 叠加 `--tmpfs /home --tmpfs /root` 屏蔽宿主家目录并实测双系统不可见；v2 Schema 与 `validate_repo.py` 强制公开认证仅接受真实 OS 沙箱（`windows_appcontainer` / `linux_bwrap`）；GitHub CI 临时 Windows VM 注入单行 Python 目录 `ALL APPLICATION PACKAGES:RX` 与 `HF_REQUIRE_OS_SANDBOX=1`，实现双系统双版本 4/4 **零跳过**真实 OS 沙箱 CI。
  - **H4 / H3 / B1 / H6 / H7 / M2 / M4 / M5**：修复 Windows `PermissionError` 抢跑吞掉 `WinError 19/32` 及非提权 `WRITE_DAC=None` 放行；新增 Win32 `TokenIsAppContainer` 识别（同 SID AppContainer 沙箱内 `uv` 缓存准确报 `isolated_inside_appcontainer`）；ACL 检测升级为管理员白名单默认拒绝（可捕具名普通账户 `HOST\alice:(M)`）；`apply.ps1` 修复全跳过误报、逐条校验 `/remove:g` 并改为增量前置写入回滚脚本；`wsl_agy_prewarm.py` 无摘要绝不跳过或声明 verified；`audit.py` 收紧 WSL 布尔位 `0/1` 并脱敏自定义 `target_distro`；`hf_common.py` 新增字符串感知 JSONC 尾随逗号解析 `loads_jsonc` 彻底移除正则回退；对齐 `audit.ps1` WorkBuddy 托管 Skill 范围；全仓上手命令统一 `python -B -X utf8`（含冷缓存零 `.pyc` 验证）。
- **面向外部用户的采用体验全面升级（Prompt / 流程 / Issue / PR / FAQ）**：
  - [`docs/AGENT_SELF_AUDIT_PROMPT.md`](../../docs/AGENT_SELF_AUDIT_PROMPT.md) 升级为 **5 场景双语提示词库**（全流程优化 / 60s 严格零写体检 / 单端专项排查 / WSL2 双轨 / 提 Issue 零隐私诊断包）+ 4 条 AI 纠偏指令（全量兼容 PowerShell 5.1，无 `&&`）；
  - [`README.md`](../../README.md)、[`README.en.md`](../../README.en.md) 与 [`llms.txt`](../../llms.txt) 新增 **30 秒 3 路径选路表**、AI 意图路由、5 问 FAQ（含无 Python 纯 PS 兜底与明确工程安全边界）；
  - 补齐 [`.github/ISSUE_TEMPLATE/config.yml`](../../.github/ISSUE_TEMPLATE/config.yml) 与双语 [`.github/ISSUE_TEMPLATE/bug-or-help.yml`](../../.github/ISSUE_TEMPLATE/bug-or-help.yml)，将 `harness-regression.yml` 由 6 端补齐至 **7 端（+OpenCode）**，清理 [`.github/PULL_REQUEST_TEMPLATE.md`](../../.github/PULL_REQUEST_TEMPLATE.md) 过期脚本引用并同步 [`CONTRIBUTING.md`](../../CONTRIBUTING.md)。

### 2026-12-21 — Session 27（Project Lead: Antigravity — `v2.4.0` 三阶段产品形态 `Diagnose → Plan → Sandbox Verify` 与通用家庭版 Hyper-V 生成器）
- **架构演进（[`ADR-009`](../../docs/decisions/ADR-009-three-stage-diagnose-plan-sandbox-verify.md) + [`scripts/hf.py`](../../scripts/hf.py)）**：在不重写现有引擎、保持零依赖与冷缓存零写入前提下，统一收束为 `diagnose`（零写入只读诊断 + 4 档沙箱后端探测）→ `plan`（按 `--tier all|p0|user|admin|wsl2|harnesses` 递进规划精确命令与回滚，默认把免 UAC 选择权交还用户）→ `verify`（`local` / `wsl2-clone` / `windows-sandbox` `.wsb` / `hyperv-vm`）。
- **通用 Windows 10/11 家庭版 Hyper-V 动态预检与安全生成器**：自动匹配本机 `CurrentBuild.UBR` 与 `C:\Windows\servicing\Packages` 的最新 `ClientEdition` 伞包并解析 XML 核验全部子包，动态生成严格 CRLF、零 `if(...)` 括号块陷阱、顶层捕获 `0`/`3010` 退出码、`/NoRestart` 且保护 WSL2 的一次性 `.bat` 及回滚命令；新增 5 项回归单测永久锁定 `cmd.exe` 解析与 `.wsb` XML 不变量，并将 `hf.py` 三阶段只读命令纳入双系统 CI 冷缓存零写入 `sys.addaudithook` 门禁。
- **产品首页与 AI 协议重构**：同步重构 [`README.md`](../../README.md)、[`README.en.md`](../../README.en.md)、[`llms.txt`](../../llms.txt) 与 [`docs/AGENT_SELF_AUDIT_PROMPT.md`](../../docs/AGENT_SELF_AUDIT_PROMPT.md)，让真实用户与轻量级 Agent 在 Hyper-V 干净 Win11 盲测中直接面向最终产品形态。

### 2026-12-21 — Session 28（Codex 工作环境复测交接）

- 完成本机 Codex 环境独立复测（原始本机快照已归档至 `.gitignore` 忽略目录 `local-snapshots/reviews/`，不入公开仓）并补充[证据台账](../../research/EVIDENCE_LEDGER.md)。记录 Git fsmonitor 跨身份管道拒绝、Git Bash 沙箱命名空间错误、编码、预检策略读取和 CLI 临时目录警告。
- 由 Antigravity 在自身会话做跨端控制变量复核并分流通用公开沉淀与本机私有维护。

### 2026-12-21 — Session 29（Project Lead: Antigravity — `v2.5.0` 单入口分层中枢、`preflight.ps1` 加固与跨 4 端通用实证沉淀）
- **单入口路由 + 三大分层归档中枢**：新增 [`docs/TROUBLESHOOTING.md`](../../docs/TROUBLESHOOTING.md)（12 条高频故障症状直查表，覆盖 PowerShell/Codex 沙箱/OpenCode 无头编码/WSL2/Electron 包装器等）、[`docs/AGENT_RULES_AND_CONSTRAINTS.md`](../../docs/AGENT_RULES_AND_CONSTRAINTS.md)（`<100` 行双语 `AGENTS.md` 通用模板、4-Shell 语法红线与规则反模式）与 [`docs/AUTOMATION_AND_STANDARDS.md`](../../docs/AUTOMATION_AND_STANDARDS.md)（单一入口、声明式收敛、零唤醒哨兵、AAIF Skills、7 份 Draft 2020-12 Schema 与零跳过双 OS CI 全景架构），并同步挂载到 [`README.md`](../../README.md)、[`README.en.md`](../../README.en.md)、[`llms.txt`](../../llms.txt) 与 [`bench/validate_repo.py`](../../bench/validate_repo.py) 强制校验清单。
- **工程脚本修复与跨端通用实证**：
  - 修复 [`.agents/skills/windows-agent-preflight/scripts/preflight.ps1`](../../.agents/skills/windows-agent-preflight/scripts/preflight.ps1) 中 `Get-ExecutionPolicy -Scope CurrentUser` 在严格注册表受限会话抛 `SecurityException` 的边界，优雅降级输出 `unavailable_access_denied`（`EV-CX04`），并在 [`tests/test_harness_foundry.py`](../../tests/test_harness_foundry.py) 新增对应回归测试；
  - 将 OpenCode Desktop 无头 `pwsh -NoProfile` 代码页受控实验（`EV-OC01`：实测 `CREATE_NO_WINDOW` 下即便写 `HKCU\Console\CodePage=65001` 仍返回 OEM 936，随即撤销注册表实验值，确认仅显式 `python -B -X utf8` 或行内 UTF-8 切换可靠）、Codex 沙箱与桌面宿主对照实证（`EV-CX01` `fsmonitor` 命名管道拒绝、`EV-CX02` MSYS2 `0xC0000022` 隔离边界）及 Electron `.desktop-bin\node.cmd` 行内管道转义陷阱（`EV-H19`）统一沉淀至 [`docs/harnesses/opencode.md`](../../docs/harnesses/opencode.md)、[`docs/harnesses/codex.md`](../../docs/harnesses/codex.md)、[`docs/harnesses/deepseek-harness.md`](../../docs/harnesses/deepseek-harness.md) 与 [`research/EVIDENCE_LEDGER.md`](../../research/EVIDENCE_LEDGER.md)。
- **本机零 UAC 抛光与私有边界隔离**：本机隔离 `%USERPROFILE%\.local\bin` 过期 `uv 0.12.5` 副本（全端统一至 `0.13.13`）、通过 `%LOCALAPPDATA%\py.ini` 将 `py` 对齐至 `3.14.10`、设置 `git config --global core.autocrlf input`（全量附带备份与可运行回滚脚本）；同时完成本机桌面端私有配置同步与默认权限/剪枝恢复，并将 3 份含本机快照的审查文档迁入 `.gitignore` 忽略目录 `local-snapshots/reviews/`，保持公开仓零个人环境泄漏。
