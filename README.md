# Harness Foundry — Windows & WSL2 AI Agent 执行优化与自愈底座

[![Repo Validation CI](https://github.com/EarthSeek/harness-foundry/actions/workflows/ci.yml/badge.svg)](https://github.com/EarthSeek/harness-foundry/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+ Stdlib Only](https://img.shields.io/badge/Python-3.10%2B%20Stdlib%20Only-3776AB.svg)](scripts/audit.py)
[![Agent Skills: AAIF](https://img.shields.io/badge/Agent%20Skills-agentskills.io-00A86B.svg)](docs/SKILLS.md)

**简体中文** | [English](README.en.md) | [AI 机器入口 `llms.txt`](llms.txt) | [一键提示词](docs/AGENT_SELF_AUDIT_PROMPT.md) | [4 项跨端 Skills](docs/SKILLS.md)

> **让 Windows 11 与 WSL2 上的 AI 编程 Agent 跑得更快、更省 Token、更稳不报错——且绝不降模型、不降思考强度、不关闭系统沙箱。**
>
> 全面覆盖 **OpenAI Codex、DeepSeek Harness (DSH)、腾讯 WorkBuddy、Google Antigravity、OpenCode、智谱 ZCode、Anthropic Claude Code** 七款主流 Harness。仓库内**所有数据与图表均为同机控制变量「优化前 vs 优化后」实测对比**，无无关历史陈列、无花哨前端负担。

---

## 30 秒上手：直接把本仓库发给你的本机 AI

只需复制下方 1 段话发给你正在使用的任意 AI 编程 Agent（支持联网直接读仓，也内置无联网 `git clone` 兜底）。Agent 会自动读取 [`llms.txt`](llms.txt) 并调用零依赖脚本 [`scripts/audit.py`](scripts/audit.py)，按**「只读摸底 → 你确认批准 → 每优化完 1 步立刻给出该步对比图 → 最后出全景总结报告」**逐步改善你的电脑：

```text
请根据开源仓库 https://github.com/EarthSeek/harness-foundry 优化我这台电脑的 AI Agent 执行环境：
1. 若本机尚无该仓库，请先执行 `git clone https://github.com/EarthSeek/harness-foundry.git` 并进入目录，随后优先阅读根目录 `llms.txt`。
2. 第一阶段（不改宿主机配置，仅按 `--out` 输出本地报告；加 `--stdout-only` 则严格零落盘）：运行 `python -X utf8 scripts/audit.py --phase baseline --lang zh --out ./local-audit/baseline.json`，向我汇报本机已识别的 Harness、优化前基线与按 P0 → L1 → L2 → L3 排序的待优化清单，**暂停等我勾选批准**。
3. 第二阶段（逐步落地 + 即时对比可视化）：每完成 1 项我批准的优化，立即运行 `python -X utf8 scripts/audit.py --phase step --step <步骤编号> --baseline ./local-audit/baseline.json --lang zh`，当场给我看该步的「优化前 vs 优化后」对比表格、比例条形图和生成的对比图，再推进下一步。
4. 第三阶段（全景总结）：全部批准步骤完成后，运行 `python -X utf8 scripts/audit.py --phase summary --baseline ./local-audit/baseline.json --lang zh` 输出总结对比可视化报告。
```

> 同样支持通过标准 Agent Skills 分发（4 项实证 Skill 位于 [`.agents/skills/`](docs/SKILLS.md)，兼容 Codex / Antigravity / DSH / OpenCode / Claude Code / ZCode / WorkBuddy）。

### 三条命令零依赖直跑（不经 AI 也能 1 分钟只读自检）

```powershell
# 1. 严格零写入基线摸底（仅输出到 stdout；若需保存后续步骤对比基线，请移除 --stdout-only 并传 --out ./local-audit/baseline.json）
python -X utf8 scripts/audit.py --phase baseline --lang zh --stdout-only

# 2. v2.2 声明式期望状态只读规划（自动发现 Python/Git/Node/uv 路径，零写入；加固后可用 --mode verify 跑负向拒写与 WRITE_DAC 实测）
python -X utf8 scripts/reconcile.py --mode plan

# 3. 零唤醒哨兵只读预演（默认严格零落盘、零冷启 WSL、零进程操作；显式传 --write-state --allow-prewarm --allow-zcode-reap 才激活自愈）
python -X utf8 scripts/sentinel.py --once
```

---

## 核心实证摘要（优化前 vs 优化后一目了然）

![全流程优化前后效果全景总结](assets/charts/zh/summary.svg)

| 优化维度 | 优化前 | 优化后 | 实测变化 | 复现脚本 / 原始数据 |
|---|---|---|---|---|
| **步骤 1（P0）Shell 沙箱止血** | Codex `elevated` 每用户 MSIX `0 / 2`（`Error 5`） | 系统级 `PS 7.6.10 MSI` `5 / 5` 全通；Bash `-lc→-c` `5.75×` | **沙箱阻断清零** | [`step-before-after.json`](data/comparisons/step-before-after.json) |
| **步骤 2（L1）检索工具链替代** | `Select-String` `6,581.1 毫秒`（4,051 文件） | `rg` `479.3 毫秒` / `fd` `124.3 毫秒` | **提速 8.4× ~ 13.7×** | [`PHASE3A_EMPIRICAL_REPORT.md`](docs/PHASE3A_EMPIRICAL_REPORT.md) |
| **步骤 3（L1/L2）Python uv 缓存** | 跨卷 `C:→D:` `1,732.6 毫秒`（硬链接告警） | 同卷 `UV_CACHE_DIR` `1,136.7 毫秒`（Flask 14 包暖同步 `37 ms`） | **同卷 1.52× · 0 告警** | [`step-before-after.json`](data/comparisons/step-before-after.json) |
| **步骤 5（L3）WSL2 边界与 PATH** | `/mnt/` 9P `rg 4,921 ms` / `fd 699 ms` / PATH `247.8 ms` | 原生 `ext4` `rg 46.5 ms` / `fd 16.6 ms` / PATH `6.67 ms` | **提速 37.2× ~ 106×** | [`docs/wsl2-foundation/README.md`](docs/wsl2-foundation/README.md) |
| **真机 A/B 1（工具链与沙箱可读性）** | `110.0 秒` · 新增 Token `32,905` · 输出 `758.9 KB` | **`76.4 秒` · 新增 Token `16,948` · 输出 `5.0 KB`** | **耗时 -30.6% · Token -48.5%** | [`bench/run_codex_ab_bench.py`](bench/run_codex_ab_bench.py) |
| **真机 A/B 2（防毒化规则与截断）** | `110.7 秒` · 新增 Token `43,784` · 推理 `630` | **`76.5 秒` · 新增 Token `16,129` · 推理 `68`** | **耗时 -30.9% · Token -63.2%** | [`codex-ab-token-runs.json`](data/comparisons/codex-ab-token-runs.json) |

> **口径声明**：两组真机 Codex A/B（2026-12-08）锁定同一模型 `gpt-6-luna`、同一思考强度 `high`、同一任务提示词与真实 Windows `elevated` 沙箱，4/4 次独立外部测试门禁全部通过（归档记录字段为 `ground_truth_pytest_pass=true`）；由于为单机单对（`n = 1` 对）实证，不作统计显著性或跨机账单承诺。v2.2 复现脚本 [`bench/run_codex_ab_bench.py`](bench/run_codex_ab_bench.py) 采用 **OS 级零网络沙箱（Windows 零权限 AppContainer / Linux `bwrap`）** + 不可变夹具清单校验 + 黄金只读 stdlib `unittest` 评测器，默认 Fail-Closed，绝不在宿主直接执行被测代码。

---

## 按步骤优化与内嵌对比可视化

每完成一个优化步骤，下面立即给出该步的实测优化前后对比；你在本机运行 `scripts/audit.py --phase step --step <步骤编号>` 时，也会即时生成属于你自己电脑的同款前后对比图。

### 步骤 1（P0 最高优先级）：Shell 与沙箱止血 — 统一系统级 PowerShell 7.6.10 LTS (MSI)

- **解决什么痛点**：通过微软商店或默认 `winget` 安装的每用户 MSIX 版 PowerShell 位于 `WindowsApps`，在 Codex 受限令牌沙箱内会直接触发 `CreateProcessAsUserW failed: 5（拒绝访问）`，导致所有 Shell 命令失败。
- **怎么做**：安装官方系统级 x64 MSI（`C:\Program Files\PowerShell\7\pwsh.exe`，同时修补 `CVE-2026-121675` 并命中 DSH 第一优先路径），验证通过后卸载旧版每用户 MSIX；非交互调用带 `-NoProfile -NonInteractive` 进一步减少启动开销。
- **精确回退**：卸载 PowerShell 7.6.10 MSI 后按需装回 MSIX。
- **本步实机验证命令**：`python -X utf8 scripts/audit.py --phase step --step step1_shell --baseline ./local-audit/baseline.json --lang zh`

![步骤 1 优化前后对比](assets/charts/zh/step1_shell.svg)

---

### 步骤 2（L1 必做）：现代检索工具链 + 沙箱可读路径 + `.ripgreprc` 长行截断

- **解决什么痛点**：
  1. 默认 Windows 环境缺少 `rg` 与 `fd`，Agent 退回 PowerShell `Get-ChildItem -Recurse` / `Select-String` 或 `git grep` 慢速扫描；
  2. **真机新发现（Codex 沙箱隐藏大坑）**：即使通过默认 `winget` 安装了 `rg`/`fd`，它们默认落在每用户 `%LOCALAPPDATA%\Microsoft\WinGet\Packages\`，**Codex Windows `elevated` 沙箱账户无权访问该目录**，沙箱内运行 `rg` 仍会报「术语 `rg` 不会被识别」并回退 `git grep` 把数百 KB 的压缩 JS 灌入上下文！
- **怎么做**：
  1. 安装 `rg` 与 `fd`（若使用 Codex Windows 沙箱，请镜像至 `C:\Tools\bin` 并加入系统 PATH，**保留 WinGet 原安装**）；
  2. **关键安全要点（NTFS 叠加 ACL 陷阱）**：在 `C:\`、`D:\` 或 `C:\ProgramData` 下新建目录会默认继承 `Authenticated Users:(M)/(F)` 或 `Users:(W)`，仅做 `icacls /grant RX` 无法撤销写权！务必用 `icacls /inheritance:r` 断继承并按 `C:\Program Files\` 模板仅授予 `SYSTEM/Administrators:F` 与 `Users/CodexSandboxUsers/ALL APPLICATION PACKAGES:RX`，再用 `scripts/reconcile.py --mode verify` 实测负向拒写通过（详见 [`ADR-008`](docs/decisions/ADR-008-declarative-reconciler-and-wsl-architecture.md)）；
  3. 配置全局 `.ripgreprc`（`--max-columns=150`、`--max-columns-preview`、`--smart-case`）并设置环境变量 `RIPGREP_CONFIG_PATH`（Codex 沙箱用户放 `C:\ProgramData\ripgrep\ripgreprc`）。
- **精确回退**：移除新增 PATH 目录与 `RIPGREP_CONFIG_PATH` 环境变量。
- **本步实机验证命令**：`python -X utf8 scripts/audit.py --phase step --step step2_search --baseline ./local-audit/baseline.json --lang zh`

![步骤 2 检索微基准前后对比](assets/charts/zh/step2_search.svg)

#### 真机实测 A/B 1：开启沙箱可读 `rg`/`fd` + `.ripgreprc` + 极简守则后的真实 Token 与耗时变化

在 620+ 文件（含 6 份压缩前端包与 300 份三方存根）的真实 Bug 修复任务中，锁定 Codex `gpt-6-luna` / `high` 与同一提示词：
- **优化前**：首步 `rg` 在沙箱内找不到报错，回退 `git grep` 一次性把 **752.5 KB** 压缩包与三方存根灌入上下文，共调用 6 次命令、耗时 **110.0 秒**、消耗 **32,905** 新增输入 Token；
- **优化后**：首步 `rg` 精准命中且自动截断过滤，仅返回 **623 字节**，总输出噪音从 **758.9 KB → 5.0 KB（-99.3%）**，新增输入 Token **-48.5%**，缓存读 Token **-36.7%**，端到端耗时 **-30.6%**，双组独立外部测试门禁全通（历史归档记录字段 `ground_truth_pytest_pass=true`；v2.2 复现脚本采用 OS 沙箱隔离黄金 stdlib `unittest`）。

![真机 A/B 1 对比](assets/charts/zh/ab01_toolchain_token.svg)

---

### 步骤 3（L1 必做）：UTF-8 编码、Git 缓存与极速包管理 `uv`

- **解决什么痛点**：Windows 默认代码页（CP936）导致 Python 与 PowerShell 5.1 读写中文源码乱码；Git 默认八进制转义中文文件名且大型仓库 `git status` 卡顿；传统 `venv` / `pip` 跨盘复制缓慢。
- **怎么做**：
  1. 持久化 User 级环境变量 `PYTHONUTF8=1`、`PYTHONIOENCODING=utf-8`、`UV_CACHE_DIR`（与常用代码仓库同盘符，避免跨盘硬链接退化）；
  2. 执行 `git config --global core.quotepath false`、`core.longpaths true`、`core.fscache true`、`core.untrackedCache true`、`core.fsmonitor true`；
  3. 安装 `uv` 替代慢速环境创建与依赖安装。
- **精确回退**：`git config --global --unset <键名>` 并清空对应 User 环境变量。
- **本步实机验证命令**：`python -X utf8 scripts/audit.py --phase step --step step3_encoding_git --baseline ./local-audit/baseline.json --lang zh`

![步骤 3 Python 依赖与缓存前后对比](assets/charts/zh/step3_uv_cache.svg)

---

### 步骤 4（L1 必做）：精简防毒化 `AGENTS.md`（真机 Token 深度对比剖析）

- **解决什么痛点**：很多团队用 `/init` 自动生成数百行臃肿的架构说明，里面往往混有过时路径和「每次改动都跑全量测试」等教条。即使机器已经装好 `rg` 与 `fd`，臃肿过时的指令文件叠加未截断输出依然会让 Agent 走弯路、疯狂拉高 Token 与推理成本。
- **怎么做**：
  1. 仓库根目录仅维护一份 `<100 行` 的极简 `AGENTS.md`（加一行极简 `CLAUDE.md` 写 `@AGENTS.md`，**禁止**再建重复的 `GEMINI.md` 或 `CODEBUDDY.md` 防双载或跳过）；
  2. 第一条写明**「事实优先：若任何文档与源码或真实命令输出冲突，一律以代码实测为准」**，并约定单测优先只跑最小受影响用例。
- **本步实机验证命令**：`python -X utf8 scripts/audit.py --phase step --step step4_uv_rules --baseline ./local-audit/baseline.json --lang zh`

#### 真机实测 A/B 2：两组均已装沙箱可读 `rg`/`fd`，仅对比「380 行过时规则 + 无 `.ripgreprc`」vs「5 条防毒化规则（7 物理行）+ `.ripgreprc`」

- **优化前**：未设 `.ripgreprc` 首步即灌入 **753.1 KB** 压缩包噪音，且 380 行过时 `AGENTS.md` 诱导 Agent 额外排查旧目录并跑满 20 份无关服务全量单测；总输入达 **263,176 Token**（新增 **43,784**）、输出 **1,747 Token**（其中思考推理高达 **630**）、耗时 **110.7 秒**；
- **优化后**：首步 `rg` 仅返回 **414 字节**、精准直达目标文件与最小单测；新增输入 Token **直降 63.2%（43,784 → 16,129）**、总输入 **-64.5%**、输出 Token **-56.4%**（其中推理 Token 从 `630 → 68` 暴降 **89.2%**）、端到端耗时 **-30.9%**，双组独立外部测试门禁 100% 通过（历史归档记录字段 `ground_truth_pytest_pass=true`）！

![真机 A/B 2 对比](assets/charts/zh/ab02_context_token.svg)

---

### 步骤 5（L3 双轨进阶）：WSL2 边界治理与 PATH 净化（仅限使用 WSL2 的用户）

- **解决什么痛点**：在 WSL2 里直接读写 `/mnt/c` 或 `/mnt/d` 会穿过 9P 跨系统桥，检索慢两个数量级；同时默认开启 `appendWindowsPath=true` 会把 35 条 Windows PATH 灌入 Linux，拖慢命令查找并引发跨系统二进制误调。
- **怎么做**：
  1. 活跃 Linux 代码一律放原生 `ext4`（如 `~/projects`），绝不放 `/mnt/`，也绝不从 Windows 沙箱反向挂载 `\\wsl.localhost`；
  2. 在 `/etc/wsl.conf` 设 `[interop] appendWindowsPath=false`（强隔离盘同步设 `automount=false, interop=false`），补齐 Linux 原生 `rg`、`fd`、`uv`、`jq`、`sqlite3`、`bwrap`、`socat`、`/etc/ripgreprc`（`0644`，解决 Linux 沙箱 `$HOME` 选择性 `tmpfs` 报错）与 `inotify=512`。
- **精确回退**：还原 `/etc/wsl.conf` 备份并执行 `wsl --terminate <发行版>`。
- **本步实机验证命令**：`python -X utf8 scripts/audit.py --phase step --step step5_wsl2 --baseline ./local-audit/baseline.json --wsl-distro <发行版名> --lang zh`

![步骤 5 WSL2 边界治理前后对比](assets/charts/zh/step5_wsl2.svg)

---

### 步骤 6（全七端专项）：DSH / WorkBuddy / Codex / Antigravity / OpenCode / ZCode / Claude Code 逐端优化前后对照

`scripts/audit.py` 会自动识别你本机实际装了哪几款 Harness，只推送与你相关的项。详细操作与精确回退命令见对应专页及 [`data/playbooks/optimization-playbooks.json`](data/playbooks/optimization-playbooks.json)：

| Harness | 优化前常见坑 | 优化后达标状态 | 专项指南 |
|---|---|---|---|
| **DeepSeek Harness (DSH)** | 未设 `DSH_PERMISSION_MODE` 时默认回落全权限；大仓默认全目录索引卡顿；三方插件/钩子可能覆写权限或引入高频子进程延迟 | 持久化 `DSH_PERMISSION_MODE=workspace-write`、`resolvePwshPath()` 命中 `PS 7.6.10 MSI`、大仓排数据目录、审计第三方插件/钩子（非触发目录采用进程内早退快路径） | [`docs/harnesses/deepseek-harness.md`](docs/harnesses/deepseek-harness.md) |
| **腾讯 WorkBuddy** | `skillOverrides: user-invocable-only` 静默隐藏已挂载 Skill；误查 `.codebuddy`；建 `CODEBUDDY.md` 跳过 `AGENTS.md` | 清理意外 `skillOverrides`、核查 `%USERPROFILE%\.workbuddy\settings.json` 与进程内 Token 边界、关闭自动降模、仅维护 `AGENTS.md` | [`docs/harnesses/workbuddy.md`](docs/harnesses/workbuddy.md) |
| **OpenAI Codex** | 每用户 MSIX `pwsh` 报 `Error 5`；每用户 `%LOCALAPPDATA%` WinGet `rg`/`fd` 沙箱不可见；`C:\Tools` 继承写权隐患 | 系统级 `PS 7.6.10 MSI` + 断继承加固 `C:\Tools\bin`（含 `CodexSandboxUsers` 与 `ALL APPLICATION PACKAGES:RX`）+ 负向拒写实测通过 | [`docs/harnesses/codex.md`](docs/harnesses/codex.md) |
| **Google Antigravity** | 弱网下桌面升级后单流拉 `267 MiB` 远端服务端易撞 15 分钟超时；`wslrelay` 抢占 OAuth 端口；WSL 沙箱不挂 `~/.ripgreprc` | 回环 SSH + `ProxyCommand` + `/etc/ripgreprc` + `[wsl2] localhostForwarding=false` + `2.42+` 动态并行预热器与零唤醒哨兵；`antigravity-acp` 用真实目录入账 CC Switch | [`docs/harnesses/antigravity.md`](docs/harnesses/antigravity.md) |
| **OpenCode** | 内置 `opencode-cli.exe` 位于带版本号的 `%APPDATA%` 目录导致 `where opencode` 失败；默认子进程代码页 `936` 易乱码 | `~/.config/opencode/opencode.jsonc` 绑定 `"shell": "pwsh"`（或绝对路径）+ 版本自适配 `C:\Tools\bin\opencode.cmd` 包装器 + `~/.agents/skills/` 4 项 Skill 实机验通（`audit.ps1` 常见 Token 后缀检测为 `false`） | [`docs/harnesses/opencode.md`](docs/harnesses/opencode.md) |
| **智谱 ZCode** | 退出桌面端后 WSL 守护进程滞留 1.5–1.8 GB 内存；GUI-only 无无头 CLI | 核查 `nativeSearchEnhancementsEnabled`、WSL 盘补齐原生 CLI、哨兵自动回收闲置守护内存（`zcode stop --json`）；**运行态诚实标注未验证** | [`docs/harnesses/zcode.md`](docs/harnesses/zcode.md) |
| **Anthropic Claude Code** | Git Bash 登录态加载 83 个 `__git*` 函数致冷启超 1 秒；Windows PS 工具双进程开销 | `~/.bashrc` 加 4 行非交互守卫（`83 → 0` 个，交互态完整保留）；按需 `CLAUDE_CODE_USE_POWERSHELL_TOOL=0` 与 `idleCompaction: false` | [`docs/harnesses/claude-code.md`](docs/harnesses/claude-code.md) |

---

### P3 严禁踩坑（反模式红线）

- **严禁安装 RTK / Headroom / Caveman 等有损 CLI 压缩代理**：多源配对研究（PointFive、JetBrains SkillsBench 425 配对）证实其诱发重查，净账单持平或反涨 `+6.8%` 至 `+48.4%`。
- **严禁任务中途频繁切换模型、热插拔 MCP 或过早手动压缩**：Prompt Cache 命中主导长任务账单，破坏前缀缓存代价远大于单次省字数；失败回溯优先 `/rewind`。
- **严禁以关闭系统沙箱（Turbo / `danger-full-access`）、关闭 Windows Defender 或降级模型/思考强度来换速度**。

---

## Agent-First 仓库结构

参考 [`anthropics/skills`](https://github.com/anthropics/skills)、[`obra/superpowers`](https://github.com/obra/superpowers) 与 [`llms.txt`](https://llmstxt.org/) 规范设计，同时直接复用 [`ripgrep`](https://github.com/BurntSushi/ripgrep)、[`fd`](https://github.com/sharkdp/fd)、[`uv`](https://github.com/astral-sh/uv) 与 [`agentskills.io`](https://agentskills.io) 开放标准（详见 [`research/UPSTREAM_REUSE.md`](research/UPSTREAM_REUSE.md)）：

```text
harness-foundry/
├── README.md                         # 100% 纯中文主入口（摘要 + 步骤内嵌对比 SVG + 七端指南）
├── README.en.md                      # 100% 纯英文主入口（1:1 对应纯英文对比 SVG）
├── llms.txt                          # 机器可读仓库地图（让外部任意 AI 10 秒接管标准 3 阶段流程）
├── AGENTS.md / CLAUDE.md             # 跨端规范入口（严格 <100 行，无重复 GEMINI/CODEBUDDY 文件）
├── scripts/
│   ├── hf_common.py                  # 共享标准库基础层（字符串感知 JSONC / 脱敏 / ACL 与 Win32 所有者检查）
│   ├── audit.py                      # 零依赖单入口引擎：baseline 摸底 → step 即时对比 → summary 总结报告
│   ├── reconcile.py                  # v2.2 声明式期望状态收敛器（含负向拒写、OWNER/WRITE_DAC 校验与零漂移规划）
│   ├── sentinel.py                   # v2.2 零唤醒自愈哨兵（默认严格零写入；可选 Antigravity 预热 + 闲置 ZCode 内存回收）
│   ├── wsl_agy_prewarm.py            # Antigravity 2.38/2.42+ 动态 /releases 20 路并行预热器
│   ├── render_visuals.py             # 纯标准库双语 SVG / 终端条形图 / 极简离线 HTML 报告生成器
│   └── generate_repo_charts.py       # 由 data/comparisons/*.json 确定性生成全套中/英 SVG
├── spec/desired-state.json           # 单一声明式期望状态清单（ACL 断继承模板 / PATH / 镜像 / DSH / WSL）
├── assets/charts/{zh,en}/            # 纯中文 / 纯英文步骤内嵌对比 SVG 与全景总结 SVG
├── data/
│   ├── comparisons/                  # 严格优化前后对比数据（微基准 + 2 组真机 Codex A/B Token 实测）
│   ├── benchmarks/tier0/             # 社区可提交的脱敏标准化跨 OS 基准数据
│   ├── playbooks/                    # 20 项按 P0→L1→L2→L3→P3 排序的七端可执行清单
│   └── compatibility/                # 七款 Harness Windows + WSL2 兼容性矩阵
├── bench/
│   ├── run_tier0_env_bench.py        # 社区零 API 成本跨 OS 标准化复测脚本
│   ├── run_codex_ab_bench.py         # 真机受控 Codex A/B Token 对比实验一键复现脚本
│   └── validate_repo.py              # 统一 CI 门禁（Schema / 零 PII / 死链 / 中文翻译门禁 / SVG 一致性）
├── tests/                            # 跨平台纯标准库单元测试套件（含 ACL/脱敏/自发现门禁）
├── .agents/skills/                   # AAIF 开放标准可复用 Agent Skills（Windows / WSL2 / 双轨 / 工具链修复）
├── docs/                             # 深度实证报告、七端专页、架构决策记录 ADR-001~008
└── research/                         # 不可变原始研究档案（SHA-256 锁定）、证据台账与上游复用清单
```

---

## 社区复现、安全承诺与贡献

- **安全与可逆底线**：所有审计脚本默认严格只读零写入；所有修复脚本强制先备份（`icacls /save`、`reg export`、时间戳 `.bak`）并输出一键回滚命令，不打印任何密钥/Token/代理凭据，不关闭 Defender 或系统沙箱。
- **双平台 CI 门禁**：每次推送与 PR 均在 `ubuntu-latest` 与 `windows-latest` 自动执行 [`bench/validate_repo.py`](bench/validate_repo.py)、跨平台标准库单测（[`tests/test_harness_foundry.py`](tests/test_harness_foundry.py)）以及真实 PowerShell `ConstrainedLanguage` 冒烟测试。
- **参与贡献**：详见 [`CONTRIBUTING.md`](CONTRIBUTING.md)、[`CHANGELOG.md`](CHANGELOG.md) 与 [`ADR-008`](docs/decisions/ADR-008-declarative-reconciler-and-wsl-architecture.md)。
- **开源仓库**：[`EarthSeek/harness-foundry`](https://github.com/EarthSeek/harness-foundry)（MIT 协议）
