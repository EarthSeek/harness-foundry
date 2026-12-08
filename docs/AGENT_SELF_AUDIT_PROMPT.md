# 发给本机 AI Agent 的一键接入提示词 / One-Line Prompt for Your Local AI Agent

> **怎么确保你本机的 AI 真的能找到这个仓库、按步骤自查并在每步优化后给出前后对比图？**
> 直接把仓库地址（以及无联网兜底的 `git clone` 命令）发给任意 AI 编程 Agent（**OpenAI Codex / DeepSeek Harness (DSH) / 腾讯 WorkBuddy / Google Antigravity / 智谱 ZCode / Anthropic Claude Code / Cursor**）。
> Agent 会自动读取根目录 [`llms.txt`](../llms.txt) 并调用零依赖单入口脚本 [`scripts/audit.py`](../scripts/audit.py)，严格走完：
> **`只读摸底（保存优化前基线）→ 由你勾选批准 → 每做完 1 步立刻给出该步优化前后对比图 → 全部完成后给出总结对比报告`**。

---

## 简体中文版（直接复制 1 段发给本机 AI）

```text
请根据开源仓库 https://github.com/EarthSeek/windows-agent-optimization 优化我这台电脑的 AI Agent 执行环境：
1. 若本机尚无该仓库，请先执行 `git clone https://github.com/EarthSeek/windows-agent-optimization.git` 并进入目录；然后先读根目录 `llms.txt`。
2. 第一阶段先严格只读摸底：运行 `python -X utf8 scripts/audit.py --phase baseline --lang zh --out ./local-audit/baseline.json`，向我展示「优化前基线摘要」和按优先级（P0 → L1 → L2 → L3）排序的待优化清单，**暂停并等我确认要执行哪些步骤**（未经我批准严禁改任何宿主机配置、不降模型/思考强度、不关沙箱、不输出任何密钥或个人用户名）。
3. 第二阶段按我批准的步骤逐项执行：**每完成 1 个优化步骤，立刻运行** `python -X utf8 scripts/audit.py --phase step --step <步骤编号> --baseline ./local-audit/baseline.json --lang zh`，当场向我展示该步的「优化前 vs 优化后」对比表格、比例条形图和对比图路径，再继续下一步。
4. 全部完成后运行 `python -X utf8 scripts/audit.py --phase summary --baseline ./local-audit/baseline.json --lang zh`，给我输出最终总结对比可视化报告。
```

---

## English Version (Copy & Paste Directly to Your Local AI Agent)

```text
Please optimize my Windows / WSL2 AI coding agent environment using https://github.com/EarthSeek/windows-agent-optimization:
1. If the repo is not yet on disk, run `git clone https://github.com/EarthSeek/windows-agent-optimization.git && cd windows-agent-optimization`, then read `llms.txt` first.
2. Phase 1 (strictly read-only): run `python -X utf8 scripts/audit.py --phase baseline --lang en --out ./local-audit/baseline.json`. Show me the Before Baseline summary and prioritized plan (P0 → L1 → L2 → L3), then STOP and ask me which steps to approve (never modify host configs without approval, never downgrade model/reasoning/sandbox, never print secrets or usernames).
3. Phase 2 (step-by-step with immediate visual proof): apply one approved step at a time. Right after EACH step, run `python -X utf8 scripts/audit.py --phase step --step <STEP_ID> --baseline ./local-audit/baseline.json --lang en` and show me that step's Before-vs-After table, bar chart, and SVG path before moving on.
4. Phase 3 (final summary): once done, run `python -X utf8 scripts/audit.py --phase summary --baseline ./local-audit/baseline.json --lang en` and present the final executive Before-vs-After comparison report.
```
