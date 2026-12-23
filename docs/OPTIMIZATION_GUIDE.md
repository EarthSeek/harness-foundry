# Harness Foundry — 详细优化指南、实证摘要与七端对照

**简体中文** | [English](OPTIMIZATION_GUIDE.en.md) | [返回首页](../README.md) | [统一排障入口](TROUBLESHOOTING.md) | [AI 规则与约束](AGENT_RULES_AND_CONSTRAINTS.md) | [自动化标准化](AUTOMATION_AND_STANDARDS.md)

> 本页承接自精简后 [`README.md`](../README.md) 移出的完整实证摘要、严格口径声明、分步优化说明、步骤 5 WSL2 对比图、七端专页对照表与 P3 反模式红线（原始数值与限定语全部原样保留）。

---

## 一、实证摘要与严格口径声明

| 维度 | 优化前（本机实测） | 优化后（本机实测） | 定位与复现数据 |
|---|---|---|---|
| **步骤 1（P0）Shell 沙箱止血** | Codex `elevated` 每用户 MSIX `0 / 2`（`Error 5`） | 系统级 `PS 7.6.10 MSI` `5 / 5`；Bash `-lc→-c` `5.75×` | 消除阻断 · [`step-before-after.json`](../data/comparisons/step-before-after.json) |
| **步骤 2（L1）检索工具链** | `Select-String` `6,581.1 毫秒`（4,051 文件） | `rg` `479.3 毫秒` / `fd` `124.3 毫秒`（8.4×~13.7×） | 微基准 · [`PHASE3A_EMPIRICAL_REPORT.md`](PHASE3A_EMPIRICAL_REPORT.md) |
| **步骤 3（L1）Python `uv` 缓存** | 跨卷 `C:→D:` `1,732.6 毫秒`（硬链接告警） | 同卷 `UV_CACHE_DIR` `1,136.7 毫秒`（0 告警） | 微基准 · [`step-before-after.json`](../data/comparisons/step-before-after.json) |
| **步骤 5（L3）WSL2 边界** | `/mnt/` 9P `rg 4,921 ms` / `fd 699 ms` / PATH `247.8 ms` | 原生 `ext4` `rg 46.5 ms` / `fd 16.6 ms` / PATH `6.67 ms` | 37.2×~106× · [`docs/wsl2-foundation/README.md`](wsl2-foundation/README.md) |
| **Codex A/B 1（单对排雷案例）** | `110.0 秒` · 新增 `32,905` · 截断前输出 `758.9 KB` | `76.4 秒` · 新增 `16,948` · 截断前输出 `5.0 KB` | `n=1` 多变量 · [`codex-ab-token-runs.json`](../data/comparisons/codex-ab-token-runs.json) |
| **Codex A/B 2（单对排雷案例）** | `110.7 秒` · 新增 `43,784` · 推理 `630` | `76.5 秒` · 新增 `16,129` · 推理 `68` | `n=1` 多变量 · [`bench/run_codex_ab_bench.py`](../bench/run_codex_ab_bench.py) |

> **关键口径声明（必读）**：
> 1. **A/B 仅作单对（`n = 1` 对）多变量排雷记录，不可外推为通用省 Token / 账单承诺**：两组 Codex 实测（2026-12-08，`gpt-6-luna / high`，4/4 外部测试通过）原始数值完整保留；表中 `758.9 KB` / `759.6 KB`（首步 `752.5 KB` / `753.1 KB`）为**截断前 `aggregated_output` 原始字节**——Codex `0.174.0` 送给模型前会将单条输出截断至 **10,000 token（约 40 KB）**，并未把 752.5 KB 原文灌入上下文。
> 2. **基准配置 ≠ README 推荐配置**：基准处理组使用的 `.ripgreprc` 含 `--max-columns=240` 与 `--glob=!web/dist/*` / `--glob=!vendor/*`（针对夹具未忽略的噪音目录），而 README 推荐的通用 `.ripgreprc` 仅设 `--max-columns=150 --max-columns-preview --smart-case`；真实项目通常已由 `.gitignore` 忽略构建目录。
> 3. **时间与成本边界**：在端到端延迟中位 `5–16 秒` 的真实会话中，Shell 启动归零的时间上限有限，本仓库的首要价值是**消除兼容性故障与减少无效重试/上下文污染**；端到端费用基线建议用 [`scripts/usage_baseline.py`](../scripts/usage_baseline.py) 在本机量化跟踪。

---

## 二、按步骤优化说明与对比视图

### 步骤 1（P0）：系统级 PowerShell 7.6.10 LTS (MSI) — 规避 MSIX 跨沙箱 Error 5

- **关键坑点**：微软自 `7.6` 起 `winget` 默认装 **MSIX**（当前指向 `7.7.1.0`），在 Codex `elevated` 沙箱报 `CreateProcessAsUserW failed: 5`；且 WinGet 上 `7.6.10.0` 的 MSI 类型标识为 **`wix`**（传 `--installer-type msi` 会查不到）。
- **锁定命令（1 次 UAC）**：`winget install --id Microsoft.PowerShell --version 7.6.10.0 --source winget --installer-type wix --scope machine --accept-source-agreements --accept-package-agreements`（验通后再卸载旧 MSIX）。
- **回滚**：卸载 `PowerShell 7.6.10 MSI` 并按需装回 MSIX。

![步骤 1 优化前后对比](../assets/charts/zh/step1_shell.svg)

### 步骤 2（L1）：`rg` / `fd` + `.ripgreprc` 长行截断（含 Codex 沙箱边界）

- **做法**：安装 `rg`/`fd` 并写入 `%USERPROFILE%\.ripgreprc`（`--max-columns=150`、`--max-columns-preview`、`--smart-case`）及 `RIPGREP_CONFIG_PATH`。
- **Codex `elevated` 沙箱注意（按需可选，非默认步骤）**：每用户 `%LOCALAPPDATA%\Microsoft\WinGet\Packages\` 在 Codex 沙箱不可读且可能遮蔽内置 `rg`；**仅在 Codex 沙箱读不到工具时按需启用** `--tier admin` 镜像至 `C:\Tools\bin` 并用 `icacls /inheritance:r` 剥离继承写权（详见 [`ADR-008`](decisions/ADR-008-declarative-reconciler-and-wsl-architecture.md) 与 [`ADR-011`](decisions/ADR-011-batch-b1-repository-pruning-and-extras-split.md)）。

### 步骤 3（L1）：UTF-8、Git 缓存与 `uv` 同卷缓存

- **做法**：持久化 `PYTHONUTF8=1`、`PYTHONIOENCODING=utf-8`、同卷 `UV_CACHE_DIR`；设置 `git config --global core.fscache true`、`core.untrackedCache true`、`core.longpaths true`、`core.quotepath false`。
- **防踩坑（`EV-CX01`）**：**不要默认全局开启 `core.fsmonitor true`**——桌面端启动的 `fsmonitor--daemon` 会在 Codex Windows 沙箱内稳定报跨身份命名管道错误；仅对非 Codex 仓库用 `git config --local core.fsmonitor true`。

### 步骤 4（L1）：目标仓库精简 `<100` 行 `AGENTS.md`

- **做法**：在**你自己的业务仓库**根目录只维护一份 `<100` 行 `AGENTS.md`（加 1 行 `CLAUDE.md` 写 `@AGENTS.md`，勿建 `GEMINI.md`/`CODEBUDDY.md`），通过 `hf.py check --target-repo <你的项目>` 核查；若目标项目已存在 `GEMINI.md` 或 `CODEBUDDY.md`，`hf.py` 不会自动移走旧文件，也不会在无 `AGENTS.md` 时生成通用模板，而是拒绝自动修改并提示你比对后手动合并。

### 步骤 5（L3 可选）：WSL2 `ext4` 边界与 PATH 净化

- 活跃 Linux 项目一律放原生 `ext4`（`~/projects`），勿跨 `/mnt/` 9P 或反向挂载 `\\wsl.localhost`；`/etc/wsl.conf` 设 `appendWindowsPath=false`（沙箱盘设 `/etc/ripgreprc` `0644` 与 `inotify=512`）。

![步骤 5 WSL2 边界治理前后对比](../assets/charts/zh/step5_wsl2.svg)

---

## 三、步骤 6（七端专项）与 P3 反模式红线

| Harness | 高频坑点 | 推荐达标项 | 专页 |
|---|---|---|---|
| **DSH** | 未设 `DSH_PERMISSION_MODE` 回落全权限 | 设 `DSH_PERMISSION_MODE=workspace-write` + `PS 7.6.10 MSI` | [`deepseek-harness.md`](harnesses/deepseek-harness.md) |
| **WorkBuddy** | `skillOverrides` 静默隐藏 Skill；误建 `CODEBUDDY.md` | 清理意外 `skillOverrides`；保持 `enableModelOptimization=false` | [`workbuddy.md`](harnesses/workbuddy.md) |
| **Codex** | MSIX `Error 5`；全局 `fsmonitor` 报管道错；每用户 `rg` 不可读 | `PS 7.6.10 MSI` + `local` 关闭 `fsmonitor` + 按需加固 `C:\Tools\bin` | [`codex.md`](harnesses/codex.md) |
| **Antigravity** | 弱网拉远端服务端超时；`wslrelay` 抢 OAuth 端口 | `[wsl2] localhostForwarding=false` + `/etc/ripgreprc` + 并行预热 | [`antigravity.md`](harnesses/antigravity.md) |
| **OpenCode** | 无头 `pwsh -NoProfile` 回落 CP936；CLI 不在 PATH | `opencode.jsonc` 绑 `pwsh` + `opencode.cmd` + 显式 UTF-8（`EV-OC01`） | [`opencode.md`](harnesses/opencode.md) |
| **ZCode** | 退出后 WSL 守护滞留内存；GUI-only | 核查原生检索开关；闲置回收；运行态标注未验证 | [`zcode.md`](harnesses/zcode.md) |
| **Claude Code** | Git Bash 登录态加载 83 个 `__git*` 函数 | `~/.bashrc` 4 行非交互守卫（`83→0`）；按需关 PS 工具 | [`claude-code.md`](harnesses/claude-code.md) |

- **P3 反模式**：
  - **不作为通用方案推荐有损 CLI 输出压缩代理**：PointFive（`arXiv:2607.12161`）实测 **`RTK-ML` 净费用反涨 `+6.8%`**、**`Headroom` 反涨 `+48.4%`**，原版 **`RTK` 仅 `-2.7%` 且统计不显著（置信区间跨零）**；重查轮次和缓存失效往往抵消字数削减。
  - **禁止任务中途频繁切模型/热插拔 MCP 或过早压缩**（优先 `/rewind`）；**禁止关闭 OS 沙箱、Defender 或降级模型/思考强度**。
