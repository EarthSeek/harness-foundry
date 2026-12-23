# ADR-007：转向高 Star Agent-First 仓库结构、步骤内嵌对比可视化与真机控制变量 A/B Token 实证

- **状态**：已采纳（2026-12-08）；**部分内容已于 2026-12-23 被 [`ADR-011`](./ADR-011-batch-b1-repository-pruning-and-extras-split.md) 取代**
- **被 ADR-011 取代的部分**：`scripts/render_visuals.py`、`scripts/generate_repo_charts.py`、`scripts/audit.py` 的 SVG/HTML 生成代码，以及除 `step1_shell.svg` 和 `step5_wsl2.svg` 外的其余 10 张对比 SVG 均已删除；`audit.py` 保留命令行 Markdown 表格输出，保留的 2×2 张静态 SVG 改由 `bench/validate_repo.py` 校验存在性、XML 有效性、中文零漏译及 `data/` 数值对应关系。`llms.txt`、Agent-First 结构与 `data/` 原始实证数据继续有效。
- **取代 / 演进自**：[ADR-006](ADR-006-empirical-benchmark-analytics-repository.md)（保留其数据驱动、零 PII CI 门禁与可复现基准内核，废弃臃肿单页仪表盘与非对照历史陈列数据）

## 背景与问题诊断

在 `v0.5.0` 复盘中暴露出四项核心产品与工程问题：
1. **无关数据陈列不等于优化对比**：抽取本机历史 30 天跨模型/跨任务的六端 Prompt Cache 命中率虽具观测意义，但**无法回答「优化前怎么样、优化后怎么样」**，对外部用户没有决策价值。
2. **花哨独立网页与优化步骤割裂**：将图表集中堆放在多节 ECharts SPA 中，用户在优化过程中无法按「做完一步 → 立刻看见该步优化前后对比 → 全部做完看见全景总结」的直觉链路获得反馈。
3. **跨用户 AI 自查接入不够确定**：纯长段复制提示词未与仓库根目录的机器可读地图和单入口脚本强绑定，不同 Agent（含无外网环境）难以 100% 稳定找到仓库并按统一流程执行。
4. **中文界面残留英文字段**：数据字段名与英文枚举直接透传到中文图表和表格中，破坏了双语阅读体验。

## 决策

1. **采用高 Star Agent-First 仓库结构**：
   - 在根目录新增标准 [`llms.txt`](../../llms.txt) 机器可读地图；
   - 在 [`README.md`](../../README.md) 与 [`README.en.md`](../../README.en.md) 最顶部放置「发地址给 AI 即可接管」的 1 句话引导（含 `git clone` 无联网兜底）；
   - 新增零依赖单入口脚本 [`scripts/audit.py`](../../scripts/audit.py) 与纯双语可视化引擎 `scripts/render_visuals.py`（后者已于 `ADR-011` 删除），将流程固化为 `baseline（只读摸底）→ 逐项批准 → step（每步即时输出 Before/After 对比）→ summary（总结对比表）`。
2. **严守「只展示 Before vs After 对比」原则**：
   - 删除 `data/telemetry/six-harness-observational-profile.json`、`bench/extract_multi_harness_profile.py` 与臃肿的 `site/` SPA；
   - 新增 2 组真机 Codex（`gpt-6-luna` / `high`，`--ephemeral --ignore-user-config --json`）受控 A/B 真实 Token + 轮次 + 耗时 + 外部 `pytest` 质量门禁实验，数据落盘至 `data/comparisons/codex-ab-token-runs.json`。
3. **步骤内嵌高清纯双语 SVG + 中文翻译门禁**：
   - 在 `assets/charts/zh/` 与 `assets/charts/en/` 分别维护 1:1 对应的纯中文、纯英文对比 SVG，直接嵌入 `README.md` 与 `README.en.md` 对应步骤中；
   - 在 `bench/validate_repo.py` 增加 `zh` 资产未翻译英文 UI 词拦截门禁与双语 SVG 一致性校验。

## 影响与回退

- 仓库体积大幅精简、零前端构建与外链 CDN 依赖，在 GitHub 原生即可直观阅读每一步优化前后对比；
- 所有原始历史研究档（`research/raw/`）与 Tier 0 基准数据（`data/benchmarks/tier0/`）完整保留不受影响。
