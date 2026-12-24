# 项目当前状态与交接台账（Project Status & Handoff Log）

- **最后更新**：2026-12-23
- **当前分支 / 阶段**：PR 分支 `batch-b2/cli-and-readme`（基于最新 `main` `8150992`）— **批次 B2：精简主命令为 `check / fix / undo`、回滚边界修复与 README/`llms.txt` 瘦身（待复核与合并）**
- **当前负责人**：Antigravity（Project Lead）
- **历史归档**：`v2.5.0` 旧 `STATUS.md` 全文（含旧本机状态、完整里程碑表、待办与 Session 01–29）已完整无损归档至 [`docs/archive/STATUS_HISTORY.md`](docs/archive/STATUS_HISTORY.md)（本文件保持约 1 页以降低冷启动新输入 Token 开销）
- **公开仓库**：[`EarthSeek/harness-foundry`](https://github.com/EarthSeek/harness-foundry)（`main` 当前 `8150992`；`research/raw/` 4 份原档 SHA-256 锁定未动）

---

## 1. 阶段里程碑摘要

| 阶段 | 核心交付 | 状态 | 权威入口 |
|---|---|---|---|
| **Phase 0–3B** | 原档归档、独立审查、本机基线、Windows L1/L2 与 `PS 7.6.10 LTS MSI` 沙箱闭环 | `Done` | [`docs/PHASE2_ROLLOUT_LOG.md`](docs/PHASE2_ROLLOUT_LOG.md) · [`docs/PHASE3A_EMPIRICAL_REPORT.md`](docs/PHASE3A_EMPIRICAL_REPORT.md) |
| **Phase 4–6** | WSL2 `ext4` 公共底座、7 端优化与双轨后端、4 项 AAIF Skills、CC Switch 实库入账 | `Done` | [`docs/wsl2-foundation/README.md`](docs/wsl2-foundation/README.md) · [`docs/SKILLS.md`](docs/SKILLS.md) |
| **v1.0–v2.5** | 声明式收敛器 `reconcile.py`、零跳过双 OS OS-沙箱 CI、`hf.py` 三阶段接口与三大分层中枢 | `Done` | [`docs/AUTOMATION_AND_STANDARDS.md`](docs/AUTOMATION_AND_STANDARDS.md) · [`docs/TROUBLESHOOTING.md`](docs/TROUBLESHOOTING.md) |
| **Batch A PR (#1)** | 只读 CC Switch 用量基线、`hf.py`/`audit.py` Plan 0 收敛闭环、A/B & RTK 纠偏、文档减负 | `Merged (a07e59e)` | [`scripts/usage_baseline.py`](scripts/usage_baseline.py) · [`scripts/hf.py`](scripts/hf.py) |
| **EXP-02 PR (#2)** | Codex `tool_output_token_limit` 离线回放与决策（全部历史 `14.66%` 达门槛，`2026-12-07` 之后 `3.97%` / 约 `$9/月`，不启动第二步并保持默认） | `Merged (7cc304b)` | [`bench/replay_codex_tool_limit.py`](bench/replay_codex_tool_limit.py) · [`ADR-010`](docs/decisions/ADR-010-exp02-codex-tool-output-token-limit.md) |
| **Batch B1 PR (#4)** | 仓库删减：Hyper-V Home 与 Sentinel/Prewarmer 迁入 `extras/`、删除文本后端与多余可视化/10 张 SVG、明晰 `C:\Tools\bin` 按需定位、修复 `reconcile_user_drifts` 逐文件 SHA-256 回滚 | `Merged (8150992)` | [`ADR-011`](docs/decisions/ADR-011-batch-b1-repository-pruning-and-extras-split.md) · [`extras/hyperv-home/`](extras/hyperv-home/README.md) · [`extras/wsl-agy/`](extras/wsl-agy/README.md) |
| **Batch B2 PR** | 主入口精简为 `check / fix / undo`（保留别名）、三项回滚边界修复、README（`<=6 KB`）与 `llms.txt`（`<=3.5 KB`）瘦身并外置中英文详细指南、PS 5.1 + pwsh 7 双 Shell CI 实跑 | `In Review` | [`ADR-012`](docs/decisions/ADR-012-cli-check-fix-undo-and-slim-readme.md) · [`docs/OPTIMIZATION_GUIDE.md`](docs/OPTIMIZATION_GUIDE.md) |

---

## 2. 当前开放议题（Open Items）

1. **[Batch B2 PR Review]** 待复核并合并 Batch B2 PR；同时待 Tyler 决定是否手动将本机计划任务 `HarnessFoundry-Sentinel` 改指 `extras/wsl-agy/sentinel.py`（当前仍保留 `scripts/sentinel.py` 零写转发脚本）。
2. **[Batch C 可选实证]** Win11 `26100.9711` 下 Codex `MXC` vs `elevated` 5 次对照。
3. **[User-Observed]** WorkBuddy / DSH Desktop 重启后交互验收；Claude Code 与 ZCode 运行态继续按被动审计原则保持由用户日常观察。

---

## 3. 最近会话日志（完整历史见 [`docs/archive/STATUS_HISTORY.md`](docs/archive/STATUS_HISTORY.md)）

### 2026-12-23 — Session 33（Batch B2：`check / fix / undo` 精简入口、回滚边界修复与首页瘦身）
- **新三动词 CLI（保留 `diagnose / plan / verify` 兼容别名）**：[`scripts/hf.py`](scripts/hf.py) 新增 `check`（`--live` 等同本地验证，`--strict` 缺 `--live` 或 `--live --out` 均给提示）、`fix`（列表 `<=3 KB` 不打印脚本；`fix <id>` 按 ID 全局查找不受 `--tier` 限制并精确列出未达标变更与新建文件完整路径；`fix <id> --apply` 经 UTF-8-BOM 临时 `.ps1` 复用 `apply_cmd`、`try/finally` 落盘、`winget` 已安装码 `-1978335189`/`-1978335135` 按已安装继续且不记 `installed_pkgs`、安装超时 16 分钟、`pwsh` 启动失败回退 `powershell.exe`，复查展开 `%VAR%` 并额外核查注册表 PATH，退出码区分 `0` 已完成 / `4` 仍有待办 / `3` 拒绝 / `1` 失败；`GEMINI.md` 拒绝时给去 `--target-repo` 拆步提示）与 `undo`（独立扫 `~/.hf-state-*.json`，与 `plan` 共用 `build_rollback_script()`，支持增量落盘可重试回滚、`git --unset` 5 / `winget uninstall` `-1978335212` 幂等成功、单项失败/跳过继续还原其余部分、无 `post_*` 旧 `reconcile` 状态先另存 `.hf-pre-undo` 再还原）。
- **三项回滚边界修复与二轮复核收口**：① 无状态文件但磁盘已有 `.hf-bak` 时（`.ripgreprc`/`.wslconfig`/WorkBuddy `settings.json`）另存新备份路径写进状态文件，旧 `.hf-bak` 不动；② 工具未改过的文件被用户后改时回滚静默跳过不报错；③ 先复现确认 `step4_uv_rules` 跨两项目只记首个 `AGENTS.md`，随后改为 `agents_created_list` 逐个记录并在 `undo` 时全部处理；④ PR #5 二轮复核收口 `step2_search` 回滚（不再在拒绝时永久写死 `rg_user_edited=true`，文件还原后清零 `rg_cfg_path`/`rg_cfg_existed` 防二次 `fix+undo` 误删用户自建 `.ripgreprc`），并同步修齐顶部退出码注释、`step3` 预览与 `--global` 同口径、家目录路径脱敏为 `%USERPROFILE%\...` 及不存在 `--target-repo` 前置报错。
- **首页瘦身与详细指南外置**：[`README.md`](README.md) / [`README.en.md`](README.en.md) 均压至 `<=6 KB`、[`llms.txt`](llms.txt) 压至 `<=3.5 KB`（写明仅用户同意单项后才能加 `--apply`）；完整步骤说明、实证表、口径声明、七端表与步骤 5 对比图原样迁至 [`docs/OPTIMIZATION_GUIDE.md`](docs/OPTIMIZATION_GUIDE.md) / [`docs/OPTIMIZATION_GUIDE.en.md`](docs/OPTIMIZATION_GUIDE.en.md)；新增 [`ADR-012`](docs/decisions/ADR-012-cli-check-fix-undo-and-slim-readme.md) 并标注 `ADR-009` 取代项，CI 在 Windows 上用 `powershell.exe` 5.1 与 `pwsh` 7 各跑完整 `check → fix --apply → undo --apply` 并核验真实 `HKCU\Environment` 还原。

### 2026-12-23 — Session 32（Batch B1：仓库删减、`extras/` 拆分与 `reconcile_user_drifts` 回滚加固）
- **Hyper-V Home 与 `hf.py verify` 瘦身**：Windows 家庭版 Hyper-V 探测与 `.bat` 生成器迁至独立 [`extras/hyperv-home/enable_hyperv_home.py`](extras/hyperv-home/enable_hyperv_home.py) + [`extras/hyperv-home/README.md`](extras/hyperv-home/README.md)（测试迁至 `extras/hyperv-home/tests/`）；删除只输出文本的 `windows-sandbox` 与 `wsl2-clone` 后端，`scripts/hf.py verify` 仅保留本地验证（传入已移除后端名时退出码 `2` 并指明去向）。
- **Sentinel & Prewarmer 迁入 `extras/wsl-agy/`**：只读核查确认本机存在计划任务 `HarnessFoundry-Sentinel`（指向旧路径，未修改）；`sentinel.py` 与 `wsl_agy_prewarm.py` 迁至 `extras/wsl-agy/`（测试迁至 `extras/wsl-agy/tests/`），在 `scripts/sentinel.py` 保留极薄零写入转发脚本并在 PR 与 `extras/wsl-agy/README.md` 提供手动更新计划任务命令。
- **图表与可视化收敛**：保留 `assets/charts/{zh,en}/{step1_shell,step5_wsl2}.svg`（2×2），删除其余 10 张 SVG、`scripts/generate_repo_charts.py`、`scripts/render_visuals.py` 及 `scripts/audit.py` 的 SVG/HTML 生成代码（保留 CLI Markdown 表格与 `data/` 全量数据）；`bench/validate_repo.py` 升级为校验保留图存在、XML 有效、中文零漏译及数值与 `data/comparisons/step-before-after.json` 对应。
- **按需安全定位与逐文件 SHA-256 回滚修复**：明晰 `C:\Tools\bin` 镜像与 ACL 加固仅在 Codex 沙箱读不到工具时按需启用（非默认）；修复 `reconcile_user_drifts` 为 `.wslconfig` 与 `.workbuddy/settings.json` 分别记录 `post_sha256`，回滚时逐文件比对（未改恢复、被改不动并保留备份/记录且抛错点名、重复执行保留首次原值），并新增 4 场景端到端测试；新增 [`ADR-011`](docs/decisions/ADR-011-batch-b1-repository-pruning-and-extras-split.md) 并标注 `ADR-007/008/009` 取代项，双 OS CI 独立运行 `extras/` 测试。

### 2026-12-22 — Session 31（EXP-02：`tool_output_token_limit` 离线回放与本机定案）
- **修正计价与全量扫描（[`PR #2 复核归档`](handoffs/reviews/2026-12-22_pr2-exp02-review.md)）**：[`bench/replay_codex_tool_limit.py`](bench/replay_codex_tool_limit.py) 升级为同时扫描 `~/.codex/sessions` 与 `~/.codex/archived_sessions` 的 `.jsonl` 与 `.jsonl.zst`（同会话去重、`.zst` 解压失败显式报数），按 Codex `0.174.0` 真实顺序锚定 `pos = 紧随 token_count.input_tokens` 并在后续请求按 `cached_input_tokens > pos` 计缓存读/否则计新输入或缓存写，新增 `3 B/tok` 敏感性、CC Switch 同窗口覆盖率核对与合成测试（含 `cached=0` 缓存未命中、重复会话与损坏 `.zst` 报数）。
- **本机全量实测结果（`564` 文件 / `557` 独立会话，`2026-06-09 .. 2026-12-21`，零模型调用）**：`12,076` 次去重请求、总估算 `$729.2621`（CC Switch `130/130` 会话覆盖率 `100%`，同窗口时间戳对齐 `91.15%` 请求 / `92.64%` 费用）；全部历史 `limit=2000`（`9,600 B`）理论上限 **`$106.9103`（`14.66%` @ 4 B/tok）/ `$142.5470`（`19.55%` @ 3 B/tok 同字节上限；缩上限 `22.81%`）**，仅中间含报错 `472/3,464`（词边界；子串 `373`）；`limit=4000` 为 `6.46%` / `8.62%`。按 `2026-12-07` 分界拆解：`2026-12-07` 之前 `$614.97` 为 `16.65%`，**`2026-12-07` 之后 `$114.29` 仅 `3.97%`（`$4.54`，约 `$9/月`）**——注：同期主力模型换为 `gpt-6.3-astra`（占之后费用 `91.4%`），该差距不能归因于 `.ripgreprc`/`rg`/`fd`。
- **定案与重跑触发**：Tyler 选 A——因 `2026-12-07` 之后仅约 `$9/月` 低于试验价值，**不启动第二步付费实验并保持默认配置**（不改 `~/.codex/config.toml`，且不写成“2000 对所有人都不值得”）；主力模型更换或长日志任务明显增多时重跑离线回放，近 30 天上限达 `10%` 再考虑付费对比。已同步 [`ADR-010`](docs/decisions/ADR-010-exp02-codex-tool-output-token-limit.md)（`Accepted`）、[`VALIDATION_PLAN.md`](docs/VALIDATION_PLAN.md)、[`EV-T09`](research/EVIDENCE_LEDGER.md) 与 [`docs/harnesses/codex.md`](docs/harnesses/codex.md)。

### 2026-12-21 — Session 30（Batch A PR：用量基线、Plan 零待办收敛与口径纠偏）
- **WinGet `wix` 实测确认（`EV-PS01`）**：本机实跑 `winget show --id Microsoft.PowerShell --version 7.6.10.0 --source winget --installer-type wix --scope machine` 返回 `RC=0`（指向 `PowerShell-7.6.10-win-x64.msi`，SHA-256 `7d8daea4...`）；`hf.py` 与 Playbook 改用该锁定命令，不自建下载器。
- **Plan 0 收敛修复（`hf.py` / `audit.py`）**：补齐 `.ripgreprc` 写入与 `RIPGREP_CONFIG_PATH`、`core.fscache=true`、移除全局 `core.fsmonitor=true`（`EV-CX01`）、新增 `--target-repo` 避免误检本仓 `AGENTS.md`、去除 `verify_cmd` 对未生成 `baseline.json` 的依赖；新增隔离收敛/回滚回归单测与 `windows-latest` 干净环境 CI 实跑步骤。
- **只读用量基线（`scripts/usage_baseline.py`）**：只读解析 CC Switch SQLite（零提示词导出、显式标注按公开价折算非实际账单），按模型拆解 Antigravity（8 模型单价比均 `20.0×`，高价模型命中率偏低致加权单价比 `21.01×`、整体命中 `92.18% < 95.46%` → 未扣减旧价偏差前新输入折算费为缓存读 `1.78×`）；Codex 会话分析剔除全部图片项并显式注明 `.jsonl` 记录为写入历史前文本（不等于模型最终截断后长度）。
- **PR #1 复核闭环（[`R1`](handoffs/reviews/2026-12-21_pr1-batch-a-review.md) · [`R2`](handoffs/reviews/2026-12-22_pr1-batch-a-review-round2.md)）**：`hf.py` `apply_cmd`/`rollback` 升级为先记录原值并备份 `.ripgreprc`（只追加缺项不覆盖、重复执行保留首次原值仅合并新增改动、回滚按差还原并用 `[NullString]::Value` 清除原值为 null 的环境变量、回滚前校验 `.ripgreprc`/`AGENTS.md` SHA-256 若被用户改过则停下提示）；目标项目含 `GEMINI.md`/`CODEBUDDY.md` 时不自动移走也不生成通用模板，仅提示人工比对合并并保留为待办；收敛测试改为直接执行 `plan --json`（覆盖干净基线、自定义 `.ripgreprc`、合格 `.ripgreprc` 缺 `fd`、`git` 已有值、`fd` 不在 PATH 二次执行、冲突规则文件人工保留、回滚前文件被改中断，及 CI 无 `HF_PROCESS_ENV_ONLY` 真实 `HKCU\Environment` 零空值测试）；`usage_baseline.py` 区分 `-wal` 存在性切换 `mode=ro&immutable=1` 并补 WAL 零新增文件测试，核明 `gemini-4-carbon-high` `2026-12-01` 前 280 条被 CC Switch 回溯套新价高估 `$28.17`（扣减后 `agy` `$374.17`、新/缓比 `1.73×`），修正 Codex 会话历史前文本口径；同步修正 5 份历史文档的 `fsmonitor`/A/B/RTK 表述并把旧 `STATUS.md` 全文（含里程碑表/待办/本机状态/Session 29）补齐进归档。
