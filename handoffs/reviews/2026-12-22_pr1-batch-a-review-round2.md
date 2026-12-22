# PR #1 第二轮复核意见（Batch A: `batch-a/plan-convergence-and-telemetry-audit`）

- **日期**：2026-12-22
- **审查对象**：[`EarthSeek/harness-foundry#1`](https://github.com/EarthSeek/harness-foundry/pull/1)（commit `5adcad4`）
- **状态**：全部 4 项意见将在同分支追加提交闭环（不合并，待复核）

---

## 复核意见原文

1. 所有恢复环境变量的地方（`step2`、`step3`、`step4`、`dsh`），原值为 `null` 时传 `[NullString]::Value`，不要传 `$null`。在 CI 的临时 Windows 上加一个真实 User 级测试：原来没有该变量，执行并回滚后，`HKCU\Environment` 里不能留下空值；不要设 `HF_PROCESS_ENV_ONLY`。
2. 状态文件已存在时，保留第一次记录的原值，只合并新增的改动，不要覆盖。适用于 `step2`、`step3`、`step4`、`dsh` 和 `reconcile`。加测试：`fd` 装完但不在 PATH，连续执行两次 `plan` 和 `apply`，再回滚，`.ripgreprc` 必须逐字节恢复，且不留下 `.hf-bak`。
3. 目标项目只有 `GEMINI.md` 或 `CODEBUDDY.md`、没有 `AGENTS.md` 时，不要自动移走，也不要生成通用模板；只提示用户把规则合并进 `AGENTS.md`。已有 `AGENTS.md` 时，也要先提示内容可能不同，由用户确认后再移走。这一步允许保留为待办，相应修改“待办归 0”的测试和 README 说法。
4. 回滚前检查文件是否在执行后又被用户改过（`.ripgreprc`、`AGENTS.md`）；改过就停下提示，不要直接覆盖或删除。
