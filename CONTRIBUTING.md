# Contributing to Harness Foundry (`EarthSeek/harness-foundry`)

欢迎向本仓库提交问题反馈、多机控制变量实测对比数据、真机 A/B Token 对比实验、七端 Harness 版本兼容性变更以及经过实证的可复用 Agent Skills！

Welcome! We welcome zero-PII bug reports, multi-machine Tier 0 benchmarks, OS-sandboxed Tier 1 paired A/B telemetry, 7-Harness compatibility updates, and battle-tested Agent Skills.

---

## 1. 如何快速提 Issue（零隐私模板）/ Filing Clean Issues

请优先使用 [Issue 选择器](https://github.com/EarthSeek/harness-foundry/issues/new/choose)：
- **问题反馈 / 环境排查**：`Bug Report or Environment Help`（内置两条严格零写入诊断命令与零 PII 自查表）
- **七端版本回归 / 兼容性变化**：`Harness Compatibility or Regression`（覆盖 Codex / Antigravity / DSH / WorkBuddy / OpenCode / ZCode / Claude Code）
- **提交标准化机器基准**：`Submit Machine Benchmark Result (Tier 0)`
- **提议真机配对 A/B 实验**：`Propose Tier 1 Paired A/B Experiment`

---

## 2. 核心贡献纪律（双系统 CI 强制门禁）

所有 PR 必须在本地与 GitHub Actions 双系统 CI（`ubuntu-latest` + `windows-latest`，覆盖 Python 3.10 & 3.12、7 份 Draft 2020-12 Schema、真实 Linux `bwrap` 与真实 Windows AppContainer 零跳过测试、冷缓存零写 `sys.addaudithook`、PowerShell `ConstrainedLanguage`）全部通过：

```powershell
# PowerShell 5.1 兼容：请分条运行，勿用 &&
python -B -X utf8 bench/validate_repo.py
python -B -X utf8 -m unittest discover -s tests -v
python -B -X utf8 -m unittest discover -s extras/hyperv-home/tests -v
python -B -X utf8 -m unittest discover -s extras/wsl-agy/tests -v
```

1. **严格对比原则（禁止无关数据陈列）**：所有图表与数据必须清晰给出同一机器/同一任务下的 **优化前 (Before) vs 优化后 (After)** 对比，不接受无对照基准的孤立历史统计。
2. **零 PII / 零凭据泄露**：禁止包含真实用户名、主机名、私钥、API Token、自定义私密 WSL 发行版名、未脱敏真实 UUID 或私密项目路径（统一使用 `%USERPROFILE%`、`<user>`、`<HOST>`、`<uuid>` 与硬件匿名哈希 `machine_id`）。
3. **真实计费口径与 OS 沙箱门禁**：
   - 真机 A/B Token 实验（v2 Schema）必须在真实 OS 沙箱（`windows_appcontainer` 或 `linux_bwrap`）中完成黄金评测，并分别列出 `fresh_input_tokens`、`cached_input_tokens`、`output_tokens`、`tool_calls`、`wall_clock_s`；
   - 绝不得以降低模型等级、思考强度或关闭 OS 沙箱 / Windows Defender 作为优化前提。
4. **纯双语一致性**：中文图表与中文文档中不得残留未翻译的英文 UI 字段（CI 自动校验 `zh_leak_hits=0`、`broken_links=0` 以及保留的 2×2 张静态 SVG 在 `assets/charts/{zh,en}/` 存在、XML 有效且数值与 `data/` 一致）。
5. **不可变原档保护**：严禁修改 `research/raw/` 下任何文件；任何新增结论须同步维护 `research/EVIDENCE_LEDGER.md`。

---

## 3. 提交一份新机器的 Tier 0 标准化对比基准（零 API 成本，~30 秒）

```powershell
# 1. 运行零依赖标准合成语料基准（默认 4,000 文件；若装有 WSL2 可附加 --wsl-distro 与 --wsl-user）
python -B -X utf8 bench/run_tier0_env_bench.py --wsl-distro Ubuntu --wsl-user dev

# 2. 本地运行完整 CI 门禁与核心/extras 单测
python -B -X utf8 bench/validate_repo.py
python -B -X utf8 -m unittest discover -s tests -v
python -B -X utf8 -m unittest discover -s extras/hyperv-home/tests -v
python -B -X utf8 -m unittest discover -s extras/wsl-agy/tests -v
```

## 4. 复现或提交真机受控 Codex A/B Token 对比实验

```powershell
# 在隔离临时目录运行配对 A/B 对比（OS 沙箱评测默认 Fail-Closed，--ephemeral 零会话污染）
python -B -X utf8 bench/run_codex_ab_bench.py --model gpt-6-luna --reasoning high --out ./local-audit/codex-ab.json
```

## 5. 更新兼容性矩阵或沉淀新 Skill

- **更新兼容性**：编辑 `data/compatibility/harnesses-matrix.json` 与 `data/playbooks/optimization-playbooks.json`，并同步对应 `docs/harnesses/<name>.md`，随后运行 `python -B -X utf8 bench/validate_repo.py`。
- **新增 Skill**：仅在经过端到端实证且高频复用时，于 `.agents/skills/<name>/SKILL.md` 新增（遵循 `agentskills.io` 规范，正文 `<300` 行）。
