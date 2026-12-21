# Automation & Standardization Hub / 自动化标准化沉淀入口

> 本页汇总 `EarthSeek/harness-foundry` 如何把零散经验沉淀为**可机读、可声明式收敛、可跨端复用、可双系统 CI 强制验证**的轻量工程资产（遵循 [`ADR-001`](decisions/ADR-001-project-positioning-thin-layer.md) 薄层定位，纯标准库零第三方运行依赖）。

---

## 1. 三阶段统一产品引擎（[`ADR-009`](decisions/ADR-009-three-stage-diagnose-plan-sandbox-verify.md)）

| 阶段 | 命令入口 | 默认副作用 | 作用 |
|---|---|---|---|
| **1. Diagnose** | `python -B -X utf8 scripts/hf.py diagnose --lang zh` | 严格零写入、零 WSL 唤醒、零 PII | 一次摸清 OS/内存、7 端 Harness、递进层级欠缺与 4 档沙箱后端能力 |
| **2. Plan / Dry-Run** | `python -B -X utf8 scripts/hf.py plan --tier user --lang zh` | 严格零写入 | 按 `--tier all\|p0\|user\|admin\|wsl2\|harnesses` 给出精确命令、备份与回滚 |
| **3. Sandbox Verify** | `python -B -X utf8 scripts/hf.py verify --backend auto --lang zh` | 零写入（传 `--emit-dir` 才写生成物） | 可插拔验证：`local`、`wsl2-clone`、`windows-sandbox`（`.wsb`）、`hyperv-vm`（含通用 Windows 家庭版动态 DISM `.bat` 生成器） |

---

## 2. 声明式期望状态、自愈与可视化底层组件

| 组件 | 路径 | 职责与核心安全不变量 |
|---|---|---|
| **期望状态清单** | [`spec/desired-state.json`](../spec/desired-state.json) + [`schemas/desired-state.schema.json`](../schemas/desired-state.schema.json) | 100% 便携无本机硬编码（`auto:python_root` / `auto:git_root` / `auto:node_root` / `auto:uv_cache`），覆盖断继承 ACL、PATH、WinGet 镜像、`.ripgreprc`、WorkBuddy/DSH/OpenCode 与 `.wslconfig` |
| **状态收敛器** | [`scripts/reconcile.py`](../scripts/reconcile.py) | `--mode plan` 零写入；`--mode verify` 跑负向拒写（严判 `WinError 5/1314`）、非提权 `WRITE_DAC`、AppContainer 识别与 11 项绝对路径工具探测；`--mode apply-user --approve` 仅自愈免 UAC 用户项并先备份回读 |
| **零唤醒自愈哨兵** | [`scripts/sentinel.py`](../scripts/sentinel.py) + [`scripts/wsl_agy_prewarm.py`](../scripts/wsl_agy_prewarm.py) | 默认 `--once` 严格只读零落盘零唤醒；显式 opt-in 才启用状态持久化、Antigravity 动态并行预热（无摘要绝不跳过）与闲置 ZCode WSL 内存回收 |
| **前后对比可视化** | [`scripts/audit.py`](../scripts/audit.py) + [`scripts/render_visuals.py`](../scripts/render_visuals.py) + [`scripts/generate_repo_charts.py`](../scripts/generate_repo_charts.py) | 零依赖生成每步与全景纯中/纯英 SVG 及离线 HTML；仓库内 14 张图在 CI 中做内存重渲染字节级一致校验 |
| **共享标准库基础层** | [`scripts/hf_common.py`](../scripts/hf_common.py) | 统一字符串感知 JSONC 解析（`loads_jsonc`）、PII 脱敏、管理员白名单默认拒绝 ACL 解析及 Win32 `OwnerSID`/`TokenIsAppContainer`/`WRITE_DAC` |

---

## 3. 跨 Harness Agent Skills 标准（AAIF `agentskills.io`）

仓库维护 4 项经过端到端实证的可复用 Skill（完整清单与挂载法见 [`docs/SKILLS.md`](SKILLS.md)）：
1. [`windows-agent-preflight`](../.agents/skills/windows-agent-preflight/SKILL.md)：纯只读零写入 Windows 预检（支持 `ConstrainedLanguage` 与沙箱内 `SecurityException` 优雅降级）。
2. [`wsl2-agent-preflight`](../.agents/skills/wsl2-agent-preflight/SKILL.md)：纯只读 WSL2 预检（绝不冷启休眠实例）。
3. [`windows-wsl-dual-track-routing`](../.agents/skills/windows-wsl-dual-track-routing/SKILL.md)：Windows GUI + WSL2 强隔离双轨路由与 CC Switch 入账经验。
4. [`windows-agent-toolchain-remediation`](../.agents/skills/windows-agent-toolchain-remediation/SKILL.md)：干跑优先、先 `icacls /save` 备份并增量写入回滚脚本的受控修复工具。

---

## 4. 数据契约、证据纪律与零跳过双系统 CI

- **7 份 Draft 2020-12 JSON Schema**（[`schemas/`](../schemas/)）：覆盖期望状态、7 端兼容性矩阵、20 项 Playbook、Tier 0 跨机基准、Tier 1 配对实验、步骤对比数据与真机 A/B 门禁（v2 强制 `eval_sandbox ∈ {windows_appcontainer, linux_bwrap}`）。
- **统一本地 & CI 门禁**（[`.github/workflows/ci.yml`](../.github/workflows/ci.yml)）：在 `ubuntu-latest` 与 `windows-latest`（Python `3.10` & `3.12`）上强制运行：
  1. `python -B -X utf8 bench/validate_repo.py`（Schema / 数值回指 / 14 张 SVG 字节一致 / 中文界面泄露 `0` / 零 PII / 零死链 / `AGENTS.md < 100` 行 / `research/raw/` SHA-256 不可变）；
  2. `HF_REQUIRE_OS_SANDBOX=1` 全量单测与真实 OS 沙箱集成测试（Linux `bwrap --tmpfs /home /root` 与 Windows AppContainer **0 跳过**）；
  3. 冷 `pycache_prefix` 下 6 条核心只读命令 `sys.addaudithook` 严格零写入拦截；
  4. 真实 PowerShell `ConstrainedLanguage` 冒烟实测 `preflight.ps1` 与 `audit.ps1`。
- **如何把新经验标准化沉淀进本仓**：
  1. 新发现必须先在 [`research/EVIDENCE_LEDGER.md`](../research/EVIDENCE_LEDGER.md) 标注证据等级（A/B/C/D）与版本窗口；
  2. 严格去除本机用户名、私有插件名与个人习惯，仅沉淀跨机普适规律；
  3. 重大架构或边界变更在 [`docs/decisions/`](decisions/README.md) 增补 ADR；
  4. 按 [`CONTRIBUTING.md`](../CONTRIBUTING.md) 与 [PR 模板](../.github/PULL_REQUEST_TEMPLATE.md) 本地跑绿 `validate_repo.py` 与 `unittest` 后提交。
