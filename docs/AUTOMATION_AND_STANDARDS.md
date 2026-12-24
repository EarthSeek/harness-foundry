# Automation & Standardization Hub / 自动化标准化沉淀入口

> 本页汇总 `EarthSeek/harness-foundry` 如何把零散经验沉淀为**可机读、可声明式收敛、可跨端复用、可双系统 CI 强制验证**的轻量工程资产（遵循 [`ADR-001`](decisions/ADR-001-project-positioning-thin-layer.md) 薄层定位，纯标准库零第三方运行依赖）。

---

## 1. 精简三动词主入口（[`ADR-009`](decisions/ADR-009-three-stage-diagnose-plan-sandbox-verify.md) · [`ADR-011`](decisions/ADR-011-batch-b1-repository-pruning-and-extras-split.md) · [`ADR-012`](decisions/ADR-012-cli-check-fix-undo-and-slim-readme.md)）

| 动词 | 命令入口 | 默认副作用 | 作用 |
|---|---|---|---|
| **1. `check`** | `python -B -X utf8 scripts/hf.py check --lang zh`（`--live` 本地实测验证，支持 `--strict`） | 严格零写入、零 WSL 唤醒、零 PII | 摸清 OS/内存、7 端 Harness 与递进层级欠缺（`diagnose` / `verify` 保留为兼容别名） |
| **2. `fix`** | `python -B -X utf8 scripts/hf.py fix --lang zh` / `fix <id>` / `fix <id> --apply` | 不带 `--apply` 严格零写入 | 列出 `<3 KB` 简明待办（不打脚本）；预览单项（`--show` 看完整脚本）；经用户批准后执行单个免 UAC 自动项并读取最新用户级环境变量与注册表 PATH 复查（`0` 完成 / `4` 仍有待办 / `3` 拒绝 / `1` 失败；`plan` 保留为别名；`C:\Tools\bin` 加固仅 Codex 沙箱读不到工具时按需启用） |
| **3. `undo`** | `python -B -X utf8 scripts/hf.py undo --lang zh` / `undo <id>` / `undo <id> --apply` | 不带 `--apply` 严格零写入 | 独立扫描 `~/.hf-state-*.json`（兼容旧状态文件，不依赖 `plan` 或 `--target-repo`），与 `plan` 共用 `build_rollback_script()` 逐文件 SHA-256 保护回滚 |

---

## 2. 声明式期望状态、CLI 对比与独立 `extras/` 组件

| 组件 | 路径 | 职责与核心安全不变量 |
|---|---|---|
| **期望状态清单** | [`spec/desired-state.json`](../spec/desired-state.json) + [`schemas/desired-state.schema.json`](../schemas/desired-state.schema.json) | 100% 便携无本机硬编码（`auto:python_root` / `auto:git_root` / `auto:node_root` / `auto:uv_cache`），覆盖按需 `C:\Tools\bin` 断继承 ACL、PATH、WinGet 镜像、`.ripgreprc`、WorkBuddy/DSH/OpenCode 与 `.wslconfig` |
| **状态收敛器** | [`scripts/reconcile.py`](../scripts/reconcile.py) | `--mode plan` 零写入；`--mode verify` 跑负向拒写（严判 `WinError 5/1314`）、非提权 `WRITE_DAC`、AppContainer 识别与 11 项绝对路径工具探测；`--mode apply-user --approve` 仅自愈免 UAC 用户项并先备份回读 |
| **只读审计与命令行对比表** | [`scripts/audit.py`](../scripts/audit.py) | `--phase baseline --stdout-only` 严格零写入；`--phase step` 与 `--phase summary` 直接在终端输出前后对比 Markdown 表格与条形图（不再生成额外 SVG/HTML 文件） |
| **WSL2/Antigravity 哨兵与预热（`extras/`）** | [`extras/wsl-agy/sentinel.py`](../extras/wsl-agy/sentinel.py) + [`extras/wsl-agy/wsl_agy_prewarm.py`](../extras/wsl-agy/wsl_agy_prewarm.py) | 默认 `--once` 严格只读零落盘零唤醒；显式 opt-in 才启用状态持久化、Antigravity 动态并行预热（无摘要绝不跳过）与闲置 ZCode WSL 内存回收（[`scripts/sentinel.py`](../scripts/sentinel.py) 为既有计划任务保留极薄零写转发） |
| **Windows 家庭版 Hyper-V 离线解锁（`extras/`）** | [`extras/hyperv-home/enable_hyperv_home.py`](../extras/hyperv-home/enable_hyperv_home.py) | 动态匹配本机 `servicing\Packages` 的 `ClientEdition` 伞包并核验子包，仅传 `--emit-dir` 时生成零 `if (...)` 解析坑的一次性 CRLF `.bat` 与可逆 DISM 回滚命令 |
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
  1. `python -B -X utf8 bench/validate_repo.py`（Schema / 数值回指 / 2×2 张保留静态 SVG 存在性、XML、中文零漏译及 `data/` 数值校验 / 零 PII / 零死链 / `AGENTS.md < 100` 行 / `research/raw/` SHA-256 不可变）；
  2. `HF_REQUIRE_OS_SANDBOX=1` 全量核心单测与真实 OS 沙箱集成测试（Linux `bwrap --tmpfs /home /root` 与 Windows AppContainer **0 跳过**），外加独立运行的 `extras/hyperv-home/tests` 与 `extras/wsl-agy/tests`；
  3. 冷 `pycache_prefix` 下 7 条核心及 `extras/` 只读命令 `sys.addaudithook` 严格零写入拦截；
  4. 真实 PowerShell `ConstrainedLanguage` 冒烟实测 `preflight.ps1` 与 `audit.ps1`。
- **如何把新经验标准化沉淀进本仓**：
  1. 新发现必须先在 [`research/EVIDENCE_LEDGER.md`](../research/EVIDENCE_LEDGER.md) 标注证据等级（A/B/C/D）与版本窗口；
  2. 严格去除本机用户名、私有插件名与个人习惯，仅沉淀跨机普适规律；
  3. 重大架构或边界变更在 [`docs/decisions/`](decisions/README.md) 增补 ADR；
  4. 按 [`CONTRIBUTING.md`](../CONTRIBUTING.md) 与 [PR 模板](../.github/PULL_REQUEST_TEMPLATE.md) 本地跑绿 `validate_repo.py` 与 `unittest` 后提交。
