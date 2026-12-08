# ADR-006：演进为“可复现对比测试 × 脱敏数据集 × 可视化分析看板”的成熟 GitHub 仓库

- **状态**：`Accepted`（扩展并演进 [`ADR-001`](ADR-001-project-positioning-thin-layer.md) 与 [`ADR-005`](ADR-005-cross-harness-agent-skills-standard.md)）
- **日期**：2026-12-08
- **决策触发**：Stage A–D 已完成本机全量实证与 3 项跨 Harness Skills 沉淀；但仅沉淀供 Agent 消费的 Skill 并非终极目标，仓库需长期演进为一个**支持多机/跨版本对比测试、交互式可视化数据分析与自动化 CI 门禁迭代的成熟开源 GitHub 仓库**。

## 1. 背景与定位演进

[`ADR-001`](ADR-001-project-positioning-thin-layer.md) 在 Phase 0 确立了“轻量化兼容与实践薄层、拒绝重型监控栈与重造通用 Benchmark 平台”的边界。经过 Phase 1–6 大量一手实证后，纯 Markdown 表格面临三项瓶颈：
1. **难以横向/纵向量化对比**：Windows NTFS vs WSL2 `ext4` vs 9P、PowerShell 版本/封装形态、各 Harness 升级后的耗时与账单变化分散在多篇文档中，无法交互筛选或跨机器聚合；
2. **团队/社区贡献缺少机器可读契约**：新成员或外部贡献者缺少一键脱敏复现脚本与 JSON Schema 校验，难以安全提交新机器实测数据；
3. **缺少自动化回归与可视化反馈闭环**：需要 CI 自动校验数据合法性与零 PII 红线，并在合并后自动刷新交互式可视化看板。

## 2. 架构决策（5 层轻量闭环，坚持零重型后台）

在严格守住 `ADR-001` 反过度工程化与上游复用纪律（零后端服务、零 Docker 监控栈、零前端构建工具链、零 `pip` 第三方依赖、复用 `agent-shell-context-bench` 配对方法学与 CC Switch / 原生转录日志）的前提下，确立以下 5 层架构：

1. **契约层（`schemas/`）**：定义 `tier0-benchmark`、`tier1-ab-run`、`compatibility-matrix` 标准化 JSON Schema（Draft 2020-12），强制规定脱敏机器画像、统一单位、交替 AB/BA 顺序、真实计费口径（`fresh_input` / `cache_read` / `cache_write` / `output`）与质量否决门禁。
2. **数据层（`data/`）**：将已验证的历史实测与后续持续产出的脱敏结果沉淀为结构化 JSON（`data/benchmarks/tier0/`、`data/benchmarks/tier1/`、`data/compatibility/`、`data/timeline/`），作为文档与看板的单一事实源。
3. **测试层（`bench/`）**：提供 Python 3.10+ 纯标准库脚本：
   - **Tier 0（`run_tier0_env_bench.py`）**：零 API 成本、自动生成确定性合成语料（默认 4,000 文件、固定随机种子），跨 Windows NTFS / WSL2 `ext4` 测量 `fd`/`rg`/Shell/沙箱/PATH，一键输出脱敏 JSON；
   - **Tier 1（`extract_tier1_telemetry.py`）**：只读对接本地 CC Switch `cc-switch.db` 或原生转录日志，按真实供应商计费语义提取 Token 拆解、延迟/TTFT 并附挂质量门禁字段，零 Prompt/零 UUID 泄露；
   - **构建与门禁（`build_site_data.py` & `validate_repo.py`）**：汇总生成看板数据并承担本地与 CI 统一校验。
4. **可视化层（`site/`）**：纯静态零构建 `HTML + CSS + ECharts 5` 交互式分析看板；通过同时生成 `site/data/bundle.json`（GitHub Pages / HTTP）与 `site/data/bundle.js`（本地 `file://` 双击免 CORS 直开），实现零依赖离线/在线双模可用。
5. **持续迭代与可执行入口层（`.github/` + `.agents/skills/` + `docs/`）**：
   - GitHub Actions `ci.yml` 在每次 PR 自动执行 Schema、零 PII/UUID/密钥、死链、`AGENTS.md < 100` 行、原档 SHA-256 与 Skills 规范门禁；
   - `pages.yml` 在合并至 `main` 后自动构建并发布可视化看板至 GitHub Pages；
   - `.agents/skills/` 作为面向 AI Agent 的可执行入口，随数据集与实证持续迭代，不再孤立存在。

## 3. 不变红线（继续继承 ADR-001 ~ ADR-005）

- 严禁编造或未经脱敏提交任何实测数据（实时/历史数据均须注明采集日期、语料口径与证据等级）；
- 严禁以“原始输出 Token 削减率”替代真实计费账单展示；单次验收运行须明确标注 `single-acceptance`，不得伪装为配对 A/B 结论；
- 不得为提升吞吐而降级模型等级、思考强度或削弱 OS 沙箱保护；
- 未经用户明确授权，绝不私自创建远程仓库或推送 GitHub。
