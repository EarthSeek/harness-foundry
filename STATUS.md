# 项目当前状态与交接台账（Project Status & Handoff Log）

- **最后更新**：2026-12-07
- **当前阶段**：`Phase 2（P2-01～P2-12 含 PowerShell 7.6.10 LTS MSI 切换）与 Phase 3A/3B（零 API 实证闭环）已完成；团队指南与本地 Git 基线仓库已就绪`
- **当前负责人**：Antigravity（Project Lead）
- **下一接力角色**：用户自主使用与团队内部分享——① 日常实战观察（含你本人输入密码启动 Claude Code 验证静态前置效果）；② 团队 Windows 成员可按 [`docs/TEAM_UPGRADE_GUIDE.md`](docs/TEAM_UPGRADE_GUIDE.md) 与 [`docs/AGENT_COLLABORATION_SYSTEM.md`](docs/AGENT_COLLABORATION_SYSTEM.md) 落地改造；③ 按需再批准创建 EarthSeek 远端 GitHub 仓库推送或执行付费 API 实验（EXP-02/04）
- **宿主机与 Git 状态**：
  - 本机已落地全部 12 项受控可逆 L1/L2 配置（含 `PowerShell 7.6.10 LTS MSI` 替换 `7.7.0.0` MSIX）：见 [`docs/PHASE2_ROLLOUT_LOG.md`](docs/PHASE2_ROLLOUT_LOG.md)（全部改前原值与原文件备份存于 `local-snapshots/phase2-backups/2026-12-07/`）
  - Claude Code 启动禁令：`严格遵守`（全程未启动 `claude` 进程）
  - Windows 系统更新：`未执行`（OS 保持 `26100.4652`，Codex 保持 `elevated` 并已实测通过 `pwsh 7.6.10 MSI`）
  - 本地 Git 状态：**已初始化本地 Git 仓库（`main` 分支）并完成首个脱敏基线提交**（严格仅本地，**未创建远程仓库、未推送 GitHub**；`.gitignore` 已排除 `local-snapshots/`）

---

## 1. 阶段里程碑进度

| 阶段 | 任务项 | 状态 | 产物与说明 |
|---|---|---|---|
| **Phase 0** | 项目初始化、原档归档、索引/台账/ADR 与交接单 | `Done` | 4 份原档 SHA-256 一致、R4 无损渲染、轻量架构落地 |
| **Phase 0.5** | Codex 独立审查、快速复核与全部意见闭环 | `Done` | 闭环 B-01、B-02（独立复核通过）、CH-01～05、S-01～03 |
| **Phase 1** | 本机纯被动只读基线清点（Bucket B1） | `Done` | [`docs/BASELINE_SNAPSHOT.md`](docs/BASELINE_SNAPSHOT.md) |
| **Phase 1.5** | 授权后轻量核查（仅 DSH CLI，禁启 Claude） | `Done` | 确认 DSH 运行时 `0.2.2-rc.1`、预设剪枝/压缩启用及 `DSH_PERMISSION_MODE` 默认回落风险 |
| **Phase 2** | 全部核心 L1 + `uv` + Claude 纯静态前置 + PS `7.6.10` MSI 切换 | `Done` | 12 项（P2-01～P2-12）全部验证通过并附精确回退手册（[`docs/PHASE2_ROLLOUT_LOG.md`](docs/PHASE2_ROLLOUT_LOG.md)）；`uv 0.13.13` 已核验；Claude 仅落盘静态配置未启进程；已按零停机顺序装入通过 SHA-256 校验的 `PowerShell 7.6.10 LTS MSI` 并清理旧版 `7.7.0.0` MSIX |
| **Phase 3A/3B** | 本机零 API 成本实证基准与 `7.6.10 MSI` 兼容性闭环验证 | `Done` | [`docs/PHASE3A_EMPIRICAL_REPORT.md`](docs/PHASE3A_EMPIRICAL_REPORT.md)：① 完成 7 组 Shell 冷启矩阵、PS 5.1 vs 7.7/7.6.10 UTF-8 实测、4,051 文件 `fd`/`rg` 实测（8.4× / 13.7×）、DSH `0.2.2-rc.1` 源码核实；② **完成 Codex `elevated` 沙箱闭环**：`7.7.0` MSIX `Error 5` → 切换 `7.6.10 LTS MSI` 后 **5/5 ExitCode `0`**（含裸 `pwsh.exe` PATH 与沙箱内 UTF-8 无损读取，并记录 `ConstrainedLanguage` 模式与 `1,240 ms` 冷启实测） |
| **Phase 3C** | 按需扩展实验（EXP-01C 双 ZIP / EXP-02 / EXP-04 / EXP-05） | `Pending` | 待用户按需授权（EXP-01C 零 API；EXP-02/04 需真实 API 额度） |
| **Phase 4 / 5** | 团队指南沉淀、全仓脱敏复核与本地 Git 基线初始化 | `Done (Local Baseline)` | 已产出 [`docs/TEAM_UPGRADE_GUIDE.md`](docs/TEAM_UPGRADE_GUIDE.md) 与 [`docs/AGENT_COLLABORATION_SYSTEM.md`](docs/AGENT_COLLABORATION_SYSTEM.md)，完成 32 份文档 0 脱敏命中 / 167 处相对链接 0 失效 / 4 份原档 SHA-256 完整核验并执行本地 `git init` 首个提交（无远端、无推送） |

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
- 同步更新 `PHASE3A_EMPIRICAL_REPORT.md`、`PHASE2_ROLLOUT_LOG.md`、`BASELINE_SNAPSHOT.md`、`powershell-7.6-vs-7.7.md`、`ADR-003`、`EVIDENCE_LEDGER.md`、`codex.md`、`TEAM_UPGRADE_GUIDE.md`、`ROADMAP.md` 与 `STATUS.md`。
