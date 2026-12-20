# Contributing to Harness Foundry (`EarthSeek/harness-foundry`)

欢迎向本仓库提交多机控制变量实测对比数据、真机 A/B Token 对比实验、Harness 版本兼容性变更以及经过实证的可复用 Agent Skills！

## 1. 核心贡献纪律（CI 门禁强制校验）

所有 PR 必须通过 `python -X utf8 bench/validate_repo.py` 与 `python -X utf8 -m unittest discover -s tests -v`（双平台 GitHub Actions CI 在 `ubuntu-latest` 与 `windows-latest` `ConstrainedLanguage` 下自动强制执行）：
1. **严格对比原则（禁止无关数据陈列）**：所有图表与数据必须清晰给出同一机器/同一任务下的 **优化前 (Before) vs 优化后 (After)** 对比，不接受无对照基准的孤立历史统计。
2. **零 PII / 零凭据泄露**：禁止包含真实用户名、主机名、私钥、API Token、未脱敏真实 UUID 或私密项目路径（统一使用 `%USERPROFILE%`、`<user>`、`<uuid>` 与硬件匿名哈希 `machine_id`）。
3. **真实计费口径与安全红线**：
   - 真机 A/B Token 实验必须分别列出 `fresh_input_tokens`、`cached_input_tokens`、`output_tokens`、`tool_calls`、`wall_clock_s` 及外部单测质量门禁结果；
   - 不得以降低模型等级、思考强度或关闭 OS 沙箱作为优化前提。
4. **纯双语一致性**：中文图表与中文文档中不得残留未翻译的英文 UI 字段（CI 自动校验 `zh_leak_hits=0` 与 `assets/charts/zh/`、`assets/charts/en/` 1:1 对应）。
5. **不可变原档保护**：严禁修改 `research/raw/` 下任何文件；任何新增结论须同步维护 `research/EVIDENCE_LEDGER.md`。

## 2. 提交一份新机器的 Tier 0 标准化对比基准（零 API 成本，~30 秒）

```powershell
# 1. 运行零依赖标准合成语料基准（默认 4,000 文件；若装有 WSL2 可附加 --wsl-distro 与 --wsl-user）
python -X utf8 bench/run_tier0_env_bench.py --wsl-distro Ubuntu --wsl-user dev

# 2. 重新生成纯中文与纯英文步骤对比 SVG 图
python -X utf8 scripts/generate_repo_charts.py

# 3. 本地运行完整 CI 门禁校验
python -X utf8 bench/validate_repo.py
```

## 3. 复现或提交真机受控 Codex A/B Token 对比实验

```powershell
# 在隔离临时目录运行配对 A/B 对比（不改宿主持久配置，--ephemeral 零会话污染）
python -X utf8 bench/run_codex_ab_bench.py --model gpt-6-luna --reasoning high --out ./local-audit/codex-ab.json
```

## 4. 更新兼容性矩阵或沉淀新 Skill

- **更新兼容性**：编辑 `data/compatibility/harnesses-matrix.json` 与 `data/playbooks/optimization-playbooks.json`，并同步对应 `docs/harnesses/<name>.md`，随后运行 `python -X utf8 bench/validate_repo.py`。
- **新增 Skill**：仅在经过端到端实证且高频复用时，于 `.agents/skills/<name>/SKILL.md` 新增（遵循 `agentskills.io` 规范，正文 `<300` 行）。
