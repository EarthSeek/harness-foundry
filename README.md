<div align="right">

**简体中文** | [English](README.en.md)

</div>

# Windows AI Agent Execution Optimization

> **面向 Windows + WSL2 的 AI Coding Agent 实证对比测试、可视化数据分析、六端优先级自查与持续迭代工程平台**

本项目通过**标准化对比测试套件（`bench/`）× 脱敏结构化数据集（`data/`）× 零后端多语言交互式可视化看板（`site/`，`简体中文 / English` 可扩展主流语言）× 一键发给本机 Agent 自查提示词 × 自动化 CI 门禁（`.github/`）× 可复用 Agent Skills（`.agents/skills/`）**，系统提升 Windows + WSL2 环境下 **6 款主流 AI Agent Harness（OpenAI Codex、DeepSeek Harness (DSH)、腾讯 WorkBuddy、Google Antigravity、智谱 ZCode、Anthropic Claude Code）** 的执行效率与可靠性，同时**严守三项底线：不降低模型能力、不牺牲任务质量、不削弱安全隔离边界**。

- **项目定位（[`ADR-006`](docs/decisions/ADR-006-empirical-benchmark-analytics-repository.md)）**：规划公开归属于 **`EarthSeek/windows-agent-optimization`**（MIT 协议，当前本地验收演进、暂未推送远端）；在继承 [`ADR-001`](docs/decisions/ADR-001-project-positioning-thin-layer.md)“零重型后台、优先复用上游（[`research/UPSTREAM_REUSE.md`](research/UPSTREAM_REUSE.md)）”纪律的基础上，让**数据支撑过程、结果清晰直达、他人可直接发给本机 Agent 按优先级自查优化**；Skills（[`ADR-005`](docs/decisions/ADR-005-cross-harness-agent-skills-standard.md)）作为面向 AI Agent 的可执行入口之一随数据集同步迭代。
- **当前版本与状态**：**`v0.5.0`** — 已补齐 DSH / WorkBuddy / Codex 等全六端同等深度优先级优化清单（19 项 `P0→L1→L2→L3→P3`）与近 30 天 **11,694 次请求**全六端真实缓存命中/延迟遥测，上线中英双语可视化看板与一键自查提示词生成器（实时状态见 [`STATUS.md`](STATUS.md)）。

## 快速体验：1 分钟让本机 Agent 自查优化 & 本地直开多语言可视化看板

- **方式 A（最快直达结果）**：直接打开 [`docs/AGENT_SELF_AUDIT_PROMPT.md`](docs/AGENT_SELF_AUDIT_PROMPT.md) 复制中/英文自查提示词发给你本机的 Codex / DSH / WorkBuddy / Antigravity / ZCode / Claude Code，它会先做**严格零写入、零凭据泄露的只读体检**，再按 **`P0 → L1 → L2 → L3 → P3`** 给出清晰待办与回退命令。
- **方式 B（可视化看板按本机 Harness 动态勾选生成提示词 & 查看对比图表）**：

```powershell
# 1. 双击或浏览器打开多语言 ECharts 可视化看板（支持 file:// 离线直开与 GitHub Pages，顶部可切 简体中文 / English）
Start-Process .\site\index.html

# 2. 在你的 Windows / WSL2 工作站复现 Tier 0 标准化 4,000 文件对比基准（零 API 成本，自动脱敏）
python -X utf8 bench/run_tier0_env_bench.py --wsl-distro Ubuntu --wsl-user dev

# 3. 刷新看板静态数据包并运行全套 CI 门禁校验（Schema / 零 PII / 死链 / 原档 SHA-256 / Skills）
python -X utf8 bench/build_site_data.py
python -X utf8 bench/validate_repo.py
```

## 团队成员与 AI Agent 快速入口

- **一键发给本机 Agent 自查提示词（中英双语）**：[`docs/AGENT_SELF_AUDIT_PROMPT.md`](docs/AGENT_SELF_AUDIT_PROMPT.md) · 结构化 19 项清单 [`data/playbooks/optimization-playbooks.json`](data/playbooks/optimization-playbooks.json)
- **多语言交互式可视化数据分析看板（本地离线 / GitHub Pages）**：[`site/index.html`](site/index.html) · 汇总数据 [`site/data/bundle.json`](site/data/bundle.json)
- **可复现对比测试、六端遥测与 CI 校验脚本**：[`bench/run_tier0_env_bench.py`](bench/run_tier0_env_bench.py) · [`bench/extract_multi_harness_profile.py`](bench/extract_multi_harness_profile.py) · [`bench/extract_tier1_telemetry.py`](bench/extract_tier1_telemetry.py) · [`bench/validate_repo.py`](bench/validate_repo.py)
- **结构化脱敏数据集与 JSON Schema**：[`data/telemetry/six-harness-observational-profile.json`](data/telemetry/six-harness-observational-profile.json) · [`data/compatibility/harnesses-matrix.json`](data/compatibility/harnesses-matrix.json) · [`CONTRIBUTING.md`](CONTRIBUTING.md)
- **Windows 成员升级改造手册 & 多 Agent 协作规范**：[`docs/TEAM_UPGRADE_GUIDE.md`](docs/TEAM_UPGRADE_GUIDE.md) · [`docs/AGENT_COLLABORATION_SYSTEM.md`](docs/AGENT_COLLABORATION_SYSTEM.md)
- **WSL2 基础底座 & Windows GUI + WSL2 双轨实机验收**：[`docs/wsl2-foundation/README.md`](docs/wsl2-foundation/README.md) · [`docs/WINDOWS_GUI_WSL2_BACKEND_STUDY.md`](docs/WINDOWS_GUI_WSL2_BACKEND_STUDY.md)
- **跨 Harness 可复用 Agent Skills（可执行入口）**：[`docs/SKILLS.md`](docs/SKILLS.md) · [`windows-agent-preflight`](.agents/skills/windows-agent-preflight/SKILL.md) · [`wsl2-agent-preflight`](.agents/skills/wsl2-agent-preflight/SKILL.md) · [`windows-wsl-dual-track-routing`](.agents/skills/windows-wsl-dual-track-routing/SKILL.md)

---

## 核心架构：双主线 × 三级分层（L1 / L2 / L3）

项目基于四份深度研究资产的交叉核验与冲突裁定（[`ADR-002`](docs/decisions/ADR-002-dual-track-l1-l2-l3-taxonomy.md)），形成**两条优化主线**与**三级推荐体系**：

1. **主线一：Windows 全局优化** — [`docs/windows-global/README.md`](docs/windows-global/README.md)
   - 覆盖只读基线自检、UTF-8 编码、现代 CLI 检索（`rg`/`fd` & `.ripgreprc`）、Git 本地缓存、ExecutionPolicy、精简跨端执行守则、CC Switch 体检、PowerShell 7.6/7.7 专项跟踪，以及进阶期的 Dev Drive、WSL2 双轨边界、Worktree 并发与轻量化观测。
2. **主线二：六款 Harness 专项优化** — [`docs/harnesses/README.md`](docs/harnesses/README.md)

| Harness | 专项文档 | 当前状态 | 核心关注焦点 |
|---|---|---|---|
| **OpenAI Codex** | [`docs/harnesses/codex.md`](docs/harnesses/codex.md) | Stage C 已完成（Desktop `26.1201.5006.0`） | `PS 7.6.10 MSI` 实证修复 `elevated` 沙箱 5/5 通过、子代理限流=2、零 `\\wsl.localhost` 混挂、`~/.agents/skills` 联接就绪 |
| **Google Antigravity** | [`docs/harnesses/antigravity.md`](docs/harnesses/antigravity.md) | Stage C/D 已闭环（App `2.35.1`） | Windows Native 与强隔离 `Ubuntu` 26.04 回环 SSH（`wsl-ubuntu26`）双轨并行、免升级 Win11 解锁 Linux 沙箱、CC Switch 双轨统计兼容、3 项 Skill 全挂载 |
| **Anthropic Claude Code** | [`docs/harnesses/claude-code.md`](docs/harnesses/claude-code.md) | Stage C 纯静态完成（CLI `2.1.327`，严禁代启） | `.bashrc` 4 行守卫实测 `__git*` 83→0、`CLAUDE_CODE_GIT_BASH_PATH`、`idleCompaction: false`、3 项 Skill 联接与既有 `Ubuntu-24.04` 100% 保护 |
| **DeepSeek Harness (DSH)** | [`docs/harnesses/deepseek-harness.md`](docs/harnesses/deepseek-harness.md) | Stage C 已完成（运行时 `0.2.2-rc.1` / Desktop `0.14.0`） | 已设 `DSH_PERMISSION_MODE=workspace-write` 堵住默认全权限缺口、`resolvePwshPath()` 命中 `7.6.10` MSI、`~/.agents/skills` 3 项 Skill 实测穿透 |
| **智谱 ZCode** | [`docs/harnesses/zcode.md`](docs/harnesses/zcode.md) | Stage C/D 已闭环（Desktop `4.1.2`） | `v2/setting.json` 核验健康、`Ubuntu-ZCode` 只增不改补齐 `rg`/`fd`/`jq`/`sqlite3`（保留既有 `.zcode` 与 CC Switch `ZCode-WSL`）、3 项 Skill 联接就绪 |
| **腾讯 WorkBuddy** | [`docs/harnesses/workbuddy.md`](docs/harnesses/workbuddy.md) | Stage C 已完成（Desktop `5.12.3`，CLI 未装） | 实机修正运行目录为 `~/.workbuddy/`、148 条文件沙箱规则与 `enableModelOptimization=false` 健康、`~/.workbuddy/skills` 联接就绪 |

### 三级分层与排雷口径

- **L1 必做（Baseline）**：证据充分（A/B 或高确定性 C+）、保留 Windows 原生体验、极低风险、全部可逆的止损与防试错基线。
- **L2 可选（Scenario-driven）**：视具体仓库规模、批处理需求或本机检查结果按需启用（如原生 LSP、PTC/Code Mode、ReFS Dev Drive、输出截断定标、`promptCacheTtl: "1h"`）。
- **L3 进阶（Power-user & Engineering）**：面向重度多 Agent 并发、Linux 科研计算与长期观测（WSL2 ext4 算存同域、Git Worktree 并发与共享缓存、`.wslconfig` 调优、轻量本地 OTel + ETW 诊断、Behavioral Skills & Fail-Closed Hooks）。
- **P3 反模式排雷（Explicitly Excluded）**：已被多源实证证伪或破坏安全的做法（如 RTK/Headroom/Caveman 有损压缩代理、过早压低自动压缩阈值、关闭沙箱/Turbo 模式、混挂 `\\wsl.localhost`）。

---

## 专项开放研究：PowerShell 7.6 LTS vs 7.7 STS

针对“PowerShell 7.6 LTS 与 7.7 STS 的版本、安装形态（MSI / MSIX / ZIP）与六款 Harness 兼容性”，本项目**严格不预设结论**（[`ADR-003`](docs/decisions/ADR-003-powershell-7.6-vs-7.7-open-investigation.md)）。详见专题追踪文档：[`research/topics/powershell-7.6-vs-7.7.md`](research/topics/powershell-7.6-vs-7.7.md)。

---

## 仓库目录导览

```text
.
├── README.md                             # 项目总览、快速体验与导览（本文件）
├── LICENSE / CONTRIBUTING.md / CHANGELOG.md # MIT 开源许可、贡献指南与版本变更记录
├── AGENTS.md                             # 跨 Agent 项目工作规范（<100 行，冷启动必读）
├── CLAUDE.md                             # 极简 @AGENTS.md 桥接文件（适配 Claude Code）
├── .github/
│   ├── workflows/                        # ci.yml（Schema/零 PII/死链/SHA-256 门禁）& pages.yml
│   ├── ISSUE_TEMPLATE/                   # 多机基准提交、Harness 回归上报、A/B 实验提案表单
│   └── PULL_REQUEST_TEMPLATE.md          # PR 脱敏与方法学核对清单
├── schemas/                              # Draft 2020-12 JSON Schema（Tier 0 / Tier 1 / 兼容矩阵）
├── data/
│   ├── benchmarks/tier0/                 # 零 API 跨 OS/Shell/沙箱标准化基准 JSON
│   ├── benchmarks/tier1/                 # 真实任务 A/B 与验收遥测 JSON（真实计费口径）
│   ├── compatibility/                    # 六款 Harness 机器可读兼容性矩阵
│   └── timeline/                         # 纵向里程碑与版本迭代时间线
├── bench/
│   ├── run_tier0_env_bench.py            # 纯标准库 4,000 文件合成语料跨 OS 对比基准
│   ├── extract_tier1_telemetry.py        # CC Switch SQLite 只读零 PII 遥测抽取器
│   ├── build_site_data.py                # 看板静态双模数据包生成器（bundle.json + bundle.js）
│   └── validate_repo.py                  # 本地与 GitHub Actions 统一门禁校验器
├── site/                                 # 纯静态零构建 ECharts 5 交互式可视化分析看板
├── .agents/
│   └── skills/                           # 跨 Harness 可复用 Agent Skills（可执行入口）
│       ├── windows-agent-preflight/      # 实证 Skill #1：Windows 零写入自检
│       ├── wsl2-agent-preflight/         # 实证 Skill #2：WSL2 零写入自检
│       └── windows-wsl-dual-track-routing/ # 实证 Skill #3：Windows/WSL2 双轨路由与 CC Switch 镜像
├── ROADMAP.md                   # 长期演进路线图与分阶段实施计划
├── STATUS.md                    # 实时任务进度、阻塞项与会话交接日志
├── research/
│   ├── INDEX.md                 # 四份研究报告谱系、9 处冲突裁定与 7 项缺口
│   ├── EVIDENCE_LEDGER.md       # A/B/C/D 分级跨报告证据台账
│   ├── UPSTREAM_REUSE.md        # 开源项目、官方能力与外部实证复用清单
│   ├── topics/                  # 专题开放研究（如 PowerShell 7.6 vs 7.7）
│   ├── raw/                     # 不可变原始研究档案与 SHA-256 清单（MANIFEST.md）
│   └── derived/                 # 原始非 Markdown 档案的无损可读渲染版（R4）
├── docs/
│   ├── TEAM_UPGRADE_GUIDE.md       # 团队 Windows 成员一站式升级改造手册（L1/L2/L3/P3）
│   ├── AGENT_COLLABORATION_SYSTEM.md # 高效高质量省 Token 多 Agent 协作体系规范
│   ├── WINDOWS_GUI_WSL2_BACKEND_STUDY.md # Windows GUI + WSL2 原生后端可行性研究与 8 维矩阵
│   ├── SKILLS.md                   # 跨 Harness Skills 发现矩阵、零复制复用与渐进准入标准
│   ├── BASELINE_SNAPSHOT.md        # Phase 1 本机纯被动脱敏基线快照
│   ├── PHASE2_ROLLOUT_LOG.md       # Phase 1.5 核查与 Phase 2 L1 落地/回退记录
│   ├── PHASE3A_EMPIRICAL_REPORT.md # Phase 3A/3B 零 API 本机实证报告（冷启/检索/Codex 沙箱）
│   ├── VALIDATION_PLAN.md          # 三分法实施计划（直接采纳 / 本机检查 / 最小实验）
│   ├── windows-global/          # 主线一：Windows 全局优化（L1/L2/L3）
│   ├── wsl2-foundation/         # Stage B：WSL2 公共基础环境优化与跨 OS 实证对照
│   ├── harnesses/               # 主线二：六款 Harness 专项优化（L1/L2/L3）
│   └── decisions/               # 架构决策记录（ADR-001 ~ ADR-005）
└── handoffs/
    ├── CODEX_REVIEW_HANDOFF.md  # Codex 独立审查交接单
    └── reviews/                 # 外部/独立审查意见归档目录
```

---

## 新会话 / 新 Agent 快速恢复上下文

任何新接入的 AI Agent 或团队成员**无需依赖历史聊天记录**，只需按以下顺序读取 4 份轻量文档（总计约 2–3 分钟）：

1. [`AGENTS.md`](AGENTS.md) — 协作红线、阶段边界与证据纪律
2. [`STATUS.md`](STATUS.md) — 当前已完成项、待办项与下一步入口
3. [`ROADMAP.md`](ROADMAP.md) & [`docs/VALIDATION_PLAN.md`](docs/VALIDATION_PLAN.md) — 阶段目标与三类行动边界
4. 按当前任务直达 [`research/INDEX.md`](research/INDEX.md)、[`research/EVIDENCE_LEDGER.md`](research/EVIDENCE_LEDGER.md)、[`handoffs/CODEX_REVIEW_HANDOFF.md`](handoffs/CODEX_REVIEW_HANDOFF.md) 或目标 Harness 文档
