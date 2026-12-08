# Contributing to Windows AI Agent Execution Optimization

欢迎向本仓库提交多机实测数据、Harness 版本兼容性变更、配对 A/B 实验结果以及经过实证的可复用 Agent Skills！

## 1. 核心贡献纪律（CI 门禁强制校验）

所有 PR 必须通过 `python -X utf8 bench/validate_repo.py`：
1. **零 PII / 零凭据泄露**：禁止包含真实用户名、主机名、私钥、API Token、未脱敏真实 UUID 或私密项目路径（统一使用 `%USERPROFILE%`、`<user>`、`<uuid>` 与硬件匿名哈希 `machine_id`）；
2. **实证优先与诚实口径**：
   - Tier 0 环境对比基准必须基于可复现脚本输出；
   - Tier 1 真实任务测试必须按真实供应商计费口径分别记录 `fresh_input`、`cache_read`、`cache_write`、`output`，**严禁仅报“原始输出 Token 削减率”**；单次实机验收标注 `single-acceptance`，配对实验必须标注 `paired-AB` / `paired-BA` 及质量门禁结果；
   - 不得以降低模型等级、思考强度或关闭 OS 沙箱作为优化前提。
3. **不可变原档保护**：严禁修改 `research/raw/` 下任何文件；任何新增结论须同步维护 `research/EVIDENCE_LEDGER.md` 证据等级（A/B/C/D）与适用版本窗口。

## 2. 提交一份新机器的 Tier 0 标准化基准（零 API 成本，~30 秒）

```powershell
# 1. 运行零依赖标准合成语料基准（默认 4,000 文件；若装有 WSL2 可附加 --wsl-distro 与 --wsl-user）
python -X utf8 bench/run_tier0_env_bench.py --wsl-distro Ubuntu --wsl-user dev

# 2. 重新汇总静态看板数据
python -X utf8 bench/build_site_data.py

# 3. 本地运行完整 CI 门禁校验
python -X utf8 bench/validate_repo.py
```

完成后直接在浏览器打开 `site/index.html` 即可查看新机器数据与既有基线的对比图表，并提交 PR。

## 3. 提交一份 Tier 1 真实任务 A/B 或验收遥测记录

```powershell
# 从本地 CC Switch SQLite 数据库只读抽取脱敏 Token / 耗时指标（零 Prompt、零真实 UUID）
python -X utf8 bench/extract_tier1_telemetry.py `
  --session-prefix <6位会话前缀> `
  --experiment-id EXP-02 `
  --design-mode paired-AB `
  --arm-id B-wsl2 `
  --label "WSL2 ext4 + Linux Sandbox" `
  --exec-env "WSL2 Ubuntu 26.04 ext4" `
  --sandbox-mode "Linux Namespace" `
  --tests-passed 494 --tests-total 494 --test-duration-s 3.14
```

## 4. 更新兼容性矩阵或沉淀新 Skill

- **更新兼容性**：编辑 `data/compatibility/harnesses-matrix.json` 并同步对应 `docs/harnesses/<name>.md`，随后运行 `bench/build_site_data.py` 与 `bench/validate_repo.py`。
- **新增 Skill**：仅在经过端到端实证且高频复用时，于 `.agents/skills/<name>/SKILL.md` 新增（遵循 `agentskills.io` 规范，正文 `<300` 行）。
