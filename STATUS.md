# 项目当前状态与交接台账（Project Status & Handoff Log）

- **最后更新**：2026-12-22
- **当前分支 / 阶段**：PR 分支 `exp-02/codex-tool-output-token-limit`（基于最新 `main` `a07e59e`）— **EXP-02 第一步离线回放闭环（`2000` 节省上限 `4.06% < 10%`，不值得调，停止且未改 `~/.codex/config.toml`）**
- **当前负责人**：Antigravity（Project Lead）
- **历史归档**：`v2.5.0` 旧 `STATUS.md` 全文（含旧本机状态、完整里程碑表、待办与 Session 01–29）已完整无损归档至 [`docs/archive/STATUS_HISTORY.md`](docs/archive/STATUS_HISTORY.md)（本文件保持约 1 页以降低冷启动新输入 Token 开销）
- **公开仓库**：[`EarthSeek/harness-foundry`](https://github.com/EarthSeek/harness-foundry)（`main` 当前 `v2.5.0`；`research/raw/` 4 份原档 SHA-256 锁定未动）

---

## 1. 阶段里程碑摘要

| 阶段 | 核心交付 | 状态 | 权威入口 |
|---|---|---|---|
| **Phase 0–3B** | 原档归档、独立审查、本机基线、Windows L1/L2 与 `PS 7.6.10 LTS MSI` 沙箱闭环 | `Done` | [`docs/PHASE2_ROLLOUT_LOG.md`](docs/PHASE2_ROLLOUT_LOG.md) · [`docs/PHASE3A_EMPIRICAL_REPORT.md`](docs/PHASE3A_EMPIRICAL_REPORT.md) |
| **Phase 4–6** | WSL2 `ext4` 公共底座、7 端优化与双轨后端、4 项 AAIF Skills、CC Switch 实库入账 | `Done` | [`docs/wsl2-foundation/README.md`](docs/wsl2-foundation/README.md) · [`docs/SKILLS.md`](docs/SKILLS.md) |
| **v1.0–v2.5** | 声明式收敛器 `reconcile.py`、零跳过双 OS OS-沙箱 CI、`hf.py` 三阶段接口与三大分层中枢 | `Done` | [`docs/AUTOMATION_AND_STANDARDS.md`](docs/AUTOMATION_AND_STANDARDS.md) · [`docs/TROUBLESHOOTING.md`](docs/TROUBLESHOOTING.md) |
| **Batch A PR (#1)** | 只读 CC Switch 用量基线、`hf.py`/`audit.py` Plan 0 收敛闭环、A/B & RTK 纠偏、文档减负 | `Merged (a07e59e)` | [`scripts/usage_baseline.py`](scripts/usage_baseline.py) · [`scripts/hf.py`](scripts/hf.py) |
| **EXP-02 PR** | Codex `tool_output_token_limit` 离线回放与预注册规则（`4.06% < 10%` 止损，结论：不值得调） | `In Review` | [`bench/replay_codex_tool_limit.py`](bench/replay_codex_tool_limit.py) · [`ADR-010`](docs/decisions/ADR-010-exp02-codex-tool-output-token-limit.md) |

---

## 2. 当前开放议题（Open Items）

1. **[PR Review]** 复核并合并 `exp-02/codex-tool-output-token-limit` PR（未改本机 `~/.codex/config.toml`，最终配置维持默认由 Tyler 拍板）。
2. **[Batch B 待定]** 是否将 `Hyper-V` 生成器 / `sentinel.py` / `render_visuals.py` 移出核心或迁入 `extras/`，并将主 CLI 精简为 `check / fix / undo`。
3. **[Batch C 可选实证]** Win11 `26100.9711` 下 Codex `MXC` vs `elevated` 5 次对照（注：EXP-02 已于第一步离线回放止损结项，不再推进第二步付费实验）。
4. **[User-Observed]** WorkBuddy / DSH Desktop 重启后交互验收；Claude Code 与 ZCode 运行态继续按被动审计原则保持由用户日常观察。

---

## 3. 最近会话日志（完整历史见 [`docs/archive/STATUS_HISTORY.md`](docs/archive/STATUS_HISTORY.md)）

### 2026-12-22 — Session 31（EXP-02：`tool_output_token_limit` 离线回放与止损结项）
- **预注册规则与离线回放脚本**：新增只读零写脚本 [`bench/replay_codex_tool_limit.py`](bench/replay_codex_tool_limit.py) 与合成数据单测（跨多请求、去重、压缩、图片剔除、中文 UTF-8 字节与中间报错风险、`10%` 门槛判定），并将两步判定规则写入 [`docs/VALIDATION_PLAN.md`](docs/VALIDATION_PLAN.md) 与 [`ADR-010`](docs/decisions/ADR-010-exp02-codex-tool-output-token-limit.md)。
- **本机第一步实测结果（零模型调用，零配置改动）**：扫描 `33` 个 Codex 会话（`2,041` 去重请求、`1,781` 工具输出、剔除 `25` 张图片、`10` 次 `compacted`），实证 `input_tokens` 100% 包含 `cached_input_tokens`（`2022/2022`）且 `cache_write=0`；在总公开价估算 `$122.7960` 下，`tool_output_token_limit=2000`（`9,600 B`）不计重查开销的**理论节省上限仅 `$4.9878`（`4.06%`）**（主力模型 `gpt-6.3-astra` `$104.48` 仅 `3.44%`），且新增 `126` 条截断中 `16` 条（子串 `10` 条）`error/FAILED/Traceback` 仅出现在被删中间段；`4000`（`19,200 B`）上限仅 `$1.4013`（`1.14%`）。
- **结论与止损**：低于 `10%` 上限门槛，结论 **“不值得调”**，按协议停止并不执行第二步 24 轮付费实测；同步更新 [`EV-T09`](research/EVIDENCE_LEDGER.md) 与 [`docs/harnesses/codex.md`](docs/harnesses/codex.md)，全程未改动 `~/.codex/config.toml`。

### 2026-12-21 — Session 30（Batch A PR：用量基线、Plan 零待办收敛与口径纠偏）
- **WinGet `wix` 实测确认（`EV-PS01`）**：本机实跑 `winget show --id Microsoft.PowerShell --version 7.6.10.0 --source winget --installer-type wix --scope machine` 返回 `RC=0`（指向 `PowerShell-7.6.10-win-x64.msi`，SHA-256 `7d8daea4...`）；`hf.py` 与 Playbook 改用该锁定命令，不自建下载器。
- **Plan 0 收敛修复（`hf.py` / `audit.py`）**：补齐 `.ripgreprc` 写入与 `RIPGREP_CONFIG_PATH`、`core.fscache=true`、移除全局 `core.fsmonitor=true`（`EV-CX01`）、新增 `--target-repo` 避免误检本仓 `AGENTS.md`、去除 `verify_cmd` 对未生成 `baseline.json` 的依赖；新增隔离收敛/回滚回归单测与 `windows-latest` 干净环境 CI 实跑步骤。
- **只读用量基线（`scripts/usage_baseline.py`）**：只读解析 CC Switch SQLite（零提示词导出、显式标注按公开价折算非实际账单），按模型拆解 Antigravity（8 模型单价比均 `20.0×`，高价模型命中率偏低致加权单价比 `21.01×`、整体命中 `92.18% < 95.46%` → 未扣减旧价偏差前新输入折算费为缓存读 `1.78×`）；Codex 会话分析剔除全部图片项并显式注明 `.jsonl` 记录为写入历史前文本（不等于模型最终截断后长度）。
- **PR #1 复核闭环（[`R1`](handoffs/reviews/2026-12-21_pr1-batch-a-review.md) · [`R2`](handoffs/reviews/2026-12-22_pr1-batch-a-review-round2.md)）**：`hf.py` `apply_cmd`/`rollback` 升级为先记录原值并备份 `.ripgreprc`（只追加缺项不覆盖、重复执行保留首次原值仅合并新增改动、回滚按差还原并用 `[NullString]::Value` 清除原值为 null 的环境变量、回滚前校验 `.ripgreprc`/`AGENTS.md` SHA-256 若被用户改过则停下提示）；目标项目含 `GEMINI.md`/`CODEBUDDY.md` 时不自动移走也不生成通用模板，仅提示人工比对合并并保留为待办；收敛测试改为直接执行 `plan --json`（覆盖干净基线、自定义 `.ripgreprc`、合格 `.ripgreprc` 缺 `fd`、`git` 已有值、`fd` 不在 PATH 二次执行、冲突规则文件人工保留、回滚前文件被改中断，及 CI 无 `HF_PROCESS_ENV_ONLY` 真实 `HKCU\Environment` 零空值测试）；`usage_baseline.py` 区分 `-wal` 存在性切换 `mode=ro&immutable=1` 并补 WAL 零新增文件测试，核明 `gemini-4-carbon-high` `2026-12-01` 前 280 条被 CC Switch 回溯套新价高估 `$28.17`（扣减后 `agy` `$374.17`、新/缓比 `1.73×`），修正 Codex 会话历史前文本口径；同步修正 5 份历史文档的 `fsmonitor`/A/B/RTK 表述并把旧 `STATUS.md` 全文（含里程碑表/待办/本机状态/Session 29）补齐进归档。
