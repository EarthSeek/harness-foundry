# PR #1 复核意见（Batch A: `batch-a/plan-convergence-and-telemetry-audit`）

- **日期**：2026-12-21
- **审查对象**：[`EarthSeek/harness-foundry#1`](https://github.com/EarthSeek/harness-foundry/pull/1)（commit `ea7cf51`）
- **状态**：全部 8 项意见已在同分支追加提交闭环（未合并，待复核）

---

## 复核意见原文

1. `plan` 的 `apply` 先记录原值并备份 `.ripgreprc`；已有文件只追加缺的参数，不要覆盖。`rollback` 只撤销本次实际改动的项，并恢复原值，同时清掉当前会话的 `$env:` 变量。
2. 收敛测试改为直接执行 `plan --json` 里的 `apply_cmd` 和 `rollback`（`winget` 可用桩）。增加三种情况：已有自定义 `.ripgreprc`；`.ripgreprc` 合格但缺 `fd`；`git` 键已有值。断言回滚后文件内容和 `git` 配置与执行前完全一致。
3. 改掉 `TEAM_UPGRADE_GUIDE.md:78` 和 `windows-agent-preflight/SKILL.md:58` 的全局 `fsmonitor`；改掉 `AGENT_RULES_AND_CONSTRAINTS.md:3`、`:60` 的 A/B 说法；`TEAM_UPGRADE_GUIDE.md:153`、`docs/windows-global/README.md:96`、`UPSTREAM_REUSE.md:38` 的 RTK 说法与 `EV-T02` 对齐。
4. `usage_baseline.py`：没有 `-wal` 文件时用 `mode=ro&immutable=1`；有则保持 `mode=ro`。补一个 WAL 数据库测试，断言目录里不多出文件。
5. `gemini-4-carbon-high` 按日期拆分：`2026-12-01` 前为 `$2/$0.10/$10`，之后为 `$4/$0.20/$20`。先确认 CC Switch 是否对旧请求用了新价，再注明高估多少。
6. Codex 会话文件保存的是写入历史前的文本，不等于模型最终看到的长度。`56,437` 字符那条已超过约 `48,000` 字节的上限，请改掉“未触及截断上限”的推断。
7. 把旧 `STATUS.md` 的里程碑表、待办、本机状态和会话 29 全文补进归档。
8. 按仓库规范，把这份复核意见存到 `handoffs/reviews/`。
