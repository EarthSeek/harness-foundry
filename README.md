# Windows AI Agent 执行优化（实证对比 · 逐步可视化 · AI 即插即用）

**简体中文** | [English](README.en.md) | [AI 机器入口 `llms.txt`](llms.txt) | [一键提示词](docs/AGENT_SELF_AUDIT_PROMPT.md)

> **让 Windows 11 与 WSL2 上的 AI 编程 Agent 跑得更快、更省 Token、更稳不报错——且绝不降模型、不降思考强度、不关闭系统沙箱。**
>
> 全面覆盖 **OpenAI Codex、DeepSeek Harness (DSH)、腾讯 WorkBuddy、Google Antigravity、智谱 ZCode、Anthropic Claude Code** 六款主流 Harness。仓库内**所有数据与图表均为同机控制变量「优化前 vs 优化后」实测对比**，无无关历史陈列、无花哨前端负担。

---

## 30 秒上手：直接把本仓库发给你的本机 AI

只需复制下方 1 段话发给你正在使用的任意 AI 编程 Agent（支持联网直接读仓，也内置无联网 `git clone` 兜底）。Agent 会自动读取 [`llms.txt`](llms.txt) 并调用零依赖脚本 [`scripts/audit.py`](scripts/audit.py)，按**「只读摸底 → 你确认批准 → 每优化完 1 步立刻给出该步对比图 → 最后出全景总结报告」**逐步改善你的电脑：

```text
请根据开源仓库 https://github.com/EarthSeek/harness-foundry 优化我这台电脑的 AI Agent 执行环境：
1. 若本机尚无该仓库，请先执行 `git clone https://github.com/EarthSeek/harness-foundry.git` 并进入目录，随后优先阅读根目录 `llms.txt`。
2. 第一阶段（严格只读零写入）：运行 `python -X utf8 scripts/audit.py --phase baseline --lang zh --out ./local-audit/baseline.json`，向我汇报本机已识别的 Harness、优化前基线与按 P0 → L1 → L2 → L3 排序的待优化清单，**暂停等我勾选批准**。
3. 第二阶段（逐步落地 + 即时对比可视化）：每完成 1 项我批准的优化，立即运行 `python -X utf8 scripts/audit.py --phase step --step <步骤编号> --baseline ./local-audit/baseline.json --lang zh`，当场给我看该步的「优化前 vs 优化后」对比表格、比例条形图和生成的对比图，再推进下一步。
4. 第三阶段（全景总结）：全部批准步骤完成后，运行 `python -X utf8 scripts/audit.py --phase summary --baseline ./local-audit/baseline.json --lang zh` 输出总结对比可视化报告。
```

> 同样支持通过标准 Agent Skills 分发（`.agents/skills/`，兼容 Codex / Antigravity / DSH / Claude Code / ZCode / WorkBuddy）。

---

## 核心实证摘要（优化前 vs 优化后一目了然）

![全流程优化前后效果全景总结](assets/charts/zh/summary.svg)

| 优化维度 | 优化前 | 优化后 | 实测变化 | 复现脚本 / 原始数据 |
|---|---|---|---|---|
| **步骤 1（P0）Shell 沙箱止血** | 每用户 MSIX 报 `Error 5`（`0 / 5`） | 系统级 `PS 7.6.10 MSI`（`5 / 5` 全通） | **沙箱阻断清零** | [`step-before-after.json`](data/comparisons/step-before-after.json) |
| **步骤 2（L1）检索工具链替代** | `Select-String` `815.7 毫秒`（4,000 文件） | `rg` `240.3 毫秒` / `fd` `182.0 毫秒` | **提速 1.8× ~ 3.4×** | [`bench/run_tier0_env_bench.py`](bench/run_tier0_env_bench.py) |
| **步骤 3（L1）Python 依赖与环境** | `python -m venv` `401.7 毫秒` / 冷装 `420 毫秒` | `uv venv` `113.4 毫秒` / 暖缓存 `37 毫秒` | **提速 3.5× ~ 11.4×** | [`step-before-after.json`](data/comparisons/step-before-after.json) |
| **步骤 5（L3）WSL2 边界与 PATH** | `/mnt/` 9P `4,921 毫秒` / PATH `247.8 毫秒` | 原生 `ext4` `46.5 毫秒` / PATH `6.67 毫秒` | **提速 37.2× ~ 106×** | [`docs/wsl2-foundation/README.md`](docs/wsl2-foundation/README.md) |
| **真机 A/B 1（工具链与沙箱可读性）** | `110.0 秒` · 新增 Token `32,905` · 输出 `758.9 KB` | **`76.4 秒` · 新增 Token `16,948` · 输出 `5.0 KB`** | **耗时 -30.6% · Token -48.5%** | [`bench/run_codex_ab_bench.py`](bench/run_codex_ab_bench.py) |
| **真机 A/B 2（防毒化规则与截断）** | `110.7 秒` · 新增 Token `43,784` · 推理 `630` | **`76.5 秒` · 新增 Token `16,129` · 推理 `68`** | **耗时 -30.9% · Token -63.2%** | [`codex-ab-token-runs.json`](data/comparisons/codex-ab-token-runs.json) |

> **口径声明**：两组真机 A/B 实验锁定同一模型 `gpt-6-luna`、同一思考强度 `high`、同一代码提交与真实 Windows `elevated` 沙箱，4/4 次独立外部 `unittest` 质量门禁全部通过；由于为单机单对（`n = 1` 对）实证，欢迎社区使用 [`bench/run_codex_ab_bench.py`](bench/run_codex_ab_bench.py) 在不同机器上复现并提交数据。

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
  1. 安装 `rg` 与 `fd`（若使用 Codex Windows 沙箱，请放至沙箱可读目录如 `C:\Tools\bin` 并加入系统 PATH）；
  2. 配置全局 `.ripgreprc`（`--max-columns=240`、`--max-columns-preview`、`--smart-case`，忽略构建产物与三方目录）并设置环境变量 `RIPGREP_CONFIG_PATH`（Codex 沙箱用户放 `C:\ProgramData\ripgrep\ripgreprc`）。
- **精确回退**：移除新增 PATH 目录与 `RIPGREP_CONFIG_PATH` 环境变量。
- **本步实机验证命令**：`python -X utf8 scripts/audit.py --phase step --step step2_search --baseline ./local-audit/baseline.json --lang zh`

![步骤 2 检索微基准前后对比](assets/charts/zh/step2_search.svg)

#### 真机实测 A/B 1：开启沙箱可读 `rg`/`fd` + `.ripgreprc` + 极简守则后的真实 Token 与耗时变化

在 620+ 文件（含 6 份压缩前端包与 300 份三方存根）的真实 Bug 修复任务中，锁定 Codex `gpt-6-luna` / `high` 与同一提示词：
- **优化前**：首步 `rg` 在沙箱内找不到报错，回退 `git grep` 一次性把 **752.5 KB** 压缩包与三方存根灌入上下文，共调用 6 次命令、耗时 **110.0 秒**、消耗 **32,905** 新增输入 Token；
- **优化后**：首步 `rg` 精准命中且自动截断过滤，仅返回 **623 字节**，总输出噪音从 **758.9 KB → 5.0 KB（-99.3%）**，新增输入 Token **-48.5%**，缓存读 Token **-36.7%**，端到端耗时 **-30.6%**，外部 `unittest` 双组全通。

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

#### 真机实测 A/B 2：两组均已装沙箱可读 `rg`/`fd`，仅对比「380 行过时规则 + 无 `.ripgreprc`」vs「5 行防毒化规则 + `.ripgreprc`」

- **优化前**：未设 `.ripgreprc` 首步即灌入 **753.1 KB** 压缩包噪音，且 380 行过时 `AGENTS.md` 诱导 Agent 额外排查旧目录并跑满 20 份无关服务全量单测；总输入达 **263,176 Token**（新增 **43,784**）、输出 **1,747 Token**（其中思考推理高达 **630**）、耗时 **110.7 秒**；
- **优化后**：首步 `rg` 仅返回 **414 字节**、精准直达目标文件与最小单测；新增输入 Token **直降 63.2%（43,784 → 16,129）**、总输入 **-64.5%**、输出 Token **-56.4%**（其中推理 Token 从 `630 → 68` 暴降 **89.2%**）、端到端耗时 **-30.9%**，双组外部 `unittest` 均 100% 通过！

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

### 步骤 6（全六端专项）：DSH / WorkBuddy / Codex / Antigravity / ZCode / Claude Code 逐端优化前后对照

`scripts/audit.py` 会自动识别你本机实际装了哪几款 Harness，只推送与你相关的项。详细操作与精确回退命令见对应专页及 [`data/playbooks/optimization-playbooks.json`](data/playbooks/optimization-playbooks.json)：

| Harness | 优化前常见坑 | 优化后达标状态 | 专项指南 |
|---|---|---|---|
| **DeepSeek Harness (DSH)** | 默认权限缺口（易回落全权限）；`minimal` 持久 `pwsh` 吞错；大仓未忽略无用目录阻塞首步 | 持久化 `DSH_PERMISSION_MODE=workspace-write`；用 `Standard` 模式 + `PS 7.6.10 MSI`；大仓精简 `.gitignore` | [`docs/harnesses/deepseek-harness.md`](docs/harnesses/deepseek-harness.md) |
| **腾讯 WorkBuddy** | 误查旧目录 `.codebuddy` 漏掉真实 `.workbuddy`；误开自动降级模型优化；建 `CODEBUDDY.md` 跳过 `AGENTS.md` | 核查真实 `%USERPROFILE%\.workbuddy\settings.json` 文件沙箱生效、关闭自动降模、仅维护 `AGENTS.md`、CLI 隔离 `CODEBUDDY_CONFIG_DIR` | [`docs/harnesses/workbuddy.md`](docs/harnesses/workbuddy.md) |
| **OpenAI Codex** | 每用户 MSIX `pwsh` 报 `Error 5`；每用户 `%LOCALAPPDATA%` WinGet `rg`/`fd` 沙箱内不可见；混挂 `\\wsl.localhost` | 系统级 `PS 7.6.10 MSI` + 沙箱可读 `rg`/`fd`/`.ripgreprc`；稳守 Windows 原生轨与 `elevated`/MXC 沙箱；限制并发线程 | [`docs/harnesses/codex.md`](docs/harnesses/codex.md) |
| **Google Antigravity** | 并存 `GEMINI.md` 造成指令双重加载；WSL2 SSH 沙箱内 `~/.ripgreprc` 不可见报 `os error 2`；CC Switch 跳过 Junction | 仅保留 `AGENTS.md`；WSL2 强隔离盘配回环 SSH + `ProxyCommand` + `/etc/ripgreprc`（`0644`）；`antigravity-acp` 用真实目录实现双轨入账 | [`docs/harnesses/antigravity.md`](docs/harnesses/antigravity.md) |
| **智谱 ZCode** | `System32\bash.exe` 抢占 PATH 触发冷启卡顿；退出桌面端后 WSL 守护进程滞留 1.5–1.8 GB 内存 | 核查 `nativeSearchEnhancementsEnabled`；WSL 盘补齐原生 CLI 底座；空闲时 `zcode stop --json` 一键回收内存 | [`docs/harnesses/zcode.md`](docs/harnesses/zcode.md) |
| **Anthropic Claude Code** | Git Bash 登录态加载 83 个 `__git*` 函数致冷启超 1 秒；Windows PS 工具双进程开销 | `~/.bashrc` 加 4 行非交互守卫（`83 → 0` 个，交互态完整保留）；按需 `CLAUDE_CODE_USE_POWERSHELL_TOOL=0`；全过程按需静态核查不擅自代启 | [`docs/harnesses/claude-code.md`](docs/harnesses/claude-code.md) |

---

### P3 严禁踩坑（反模式红线）

- **严禁安装 RTK / Headroom / Caveman 等有损 CLI 压缩代理**：多源配对研究（PointFive、JetBrains SkillsBench 425 配对）证实其诱发重查，净账单持平或反涨 `+6.8%` 至 `+48.4%`。
- **严禁任务中途频繁切换模型、热插拔 MCP 或过早手动压缩**：Prompt Cache 命中主导长任务账单，破坏前缀缓存代价远大于单次省字数；失败回溯优先 `/rewind`。
- **严禁以关闭系统沙箱（Turbo / `danger-full-access`）、关闭 Windows Defender 或降级模型/思考强度来换速度**。

---

## 高 Star Agent-First 仓库结构（不重复造轮子）

参考 [`anthropics/skills`](https://github.com/anthropics/skills)、[`obra/superpowers`](https://github.com/obra/superpowers) 与 [`llms.txt`](https://llmstxt.org/) 规范设计，同时直接复用 [`ripgrep`](https://github.com/BurntSushi/ripgrep)、[`fd`](https://github.com/sharkdp/fd)、[`uv`](https://github.com/astral-sh/uv) 与 [`agentskills.io`](https://agentskills.io) 开放标准（详见 [`research/UPSTREAM_REUSE.md`](research/UPSTREAM_REUSE.md)）：

```text
harness-foundry/
├── README.md                         # 100% 纯中文主入口（摘要 + 步骤内嵌对比 SVG + 六端指南）
├── README.en.md                      # 100% 纯英文主入口（1:1 对应纯英文对比 SVG）
├── llms.txt                          # 机器可读仓库地图（让外部任意 AI 10 秒接管标准 3 阶段流程）
├── AGENTS.md / CLAUDE.md             # 跨端规范入口（严格 <100 行，无重复 GEMINI/CODEBUDDY 文件）
├── scripts/
│   ├── audit.py                      # 零依赖单入口引擎：baseline 摸底 → step 即时对比 → summary 总结报告
│   ├── reconcile.py                  # v2.0 声明式期望状态收敛器（含负向非提权拒写验证与零漂移规划）
│   ├── sentinel.py                   # v2.0 零唤醒自愈哨兵（Antigravity 版本变更自动预热 + 闲置 ZCode 内存回收）
│   ├── wsl_agy_prewarm.py            # Antigravity 2.38/2.42+ 动态 /releases 20 路并行预热器
│   ├── render_visuals.py             # 纯标准库双语 SVG / 终端条形图 / 极简离线 HTML 报告生成器
│   └── generate_repo_charts.py       # 由 data/comparisons/*.json 确定性生成全套中/英 SVG
├── spec/desired-state.json           # 单一声明式期望状态清单（ACL 断继承模板 / PATH / 镜像 / DSH / WSL）
├── assets/charts/{zh,en}/            # 纯中文 / 纯英文步骤内嵌对比 SVG 与全景总结 SVG
├── data/
│   ├── comparisons/                  # 严格优化前后对比数据（微基准 + 2 组真机 Codex A/B Token 实测）
│   ├── benchmarks/tier0/             # 社区可提交的脱敏标准化跨 OS 基准数据
│   ├── playbooks/                    # 19 项按 P0→L1→L2→L3→P3 排序的六端可执行清单
│   └── compatibility/                # 六款 Harness Windows + WSL2 兼容性矩阵
├── bench/
│   ├── run_tier0_env_bench.py        # 社区零 API 成本跨 OS 标准化复测脚本
│   ├── run_codex_ab_bench.py         # 真机受控 Codex A/B Token 对比实验一键复现脚本
│   └── validate_repo.py              # 统一 CI 门禁（Schema / 零 PII / 死链 / 中文翻译门禁 / SVG 一致性）
├── .agents/skills/                   # AAIF 开放标准可复用 Agent Skills（Windows / WSL2 / 双轨路由）
├── docs/                             # 深度实证报告、六端专页、架构决策记录 ADR-001~007
└── research/                         # 不可变原始研究档案（SHA-256 锁定）、证据台账与上游复用清单
```

---

## 社区复现与贡献

欢迎在你的 Windows 11 / WSL2 机器上运行复现脚本并提交 PR（自动经过 [`.github/workflows/ci.yml`](.github/workflows/ci.yml) 的 Schema、零 PII、死链与纯双语门禁校验），详见 [`CONTRIBUTING.md`](CONTRIBUTING.md) 与 [`CHANGELOG.md`](CHANGELOG.md)。

- **开源仓库**：[`EarthSeek/harness-foundry`](https://github.com/EarthSeek/harness-foundry)（MIT 协议）
