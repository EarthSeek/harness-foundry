# Harness Foundry — Windows & WSL2 AI Agent 兼容性与执行优化底座

[![Repo Validation CI](https://github.com/EarthSeek/harness-foundry/actions/workflows/ci.yml/badge.svg)](https://github.com/EarthSeek/harness-foundry/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-blue.svg)](LICENSE)
[![Python 3.10+ Stdlib Only](https://img.shields.io/badge/Python-3.10%2B%20Stdlib%20Only-3776AB.svg)](scripts/hf.py)

**简体中文** | [English](README.en.md) | [详细指南与实证](docs/OPTIMIZATION_GUIDE.md) | [AI 入口 `llms.txt`](llms.txt) | [排障速查](docs/TROUBLESHOOTING.md) | [AI 规则](docs/AGENT_RULES_AND_CONSTRAINTS.md)

> **一句话定位**：面向 Windows 11 与 WSL2 的 7 款 AI 编程 Agent（Codex、DSH、WorkBuddy、Antigravity、OpenCode、ZCode、Claude Code），用 **`check`（零写检查）→ `fix`（逐项审批执行）→ `undo`（精确回滚）** 消除沙箱拒绝、编码乱码与工具链故障，**绝不降模型、不降思考强度、不关闭系统沙箱或防病毒**。

## 3 条命令上手（`check` / `fix` / `undo`）

```powershell
# 1. 检查本机现状（严格零写入；加 --live 做本地实测验证，支持 --strict）
python -B -X utf8 scripts/hf.py check --lang zh --target-repo <你的项目目录>

# 2. 列出待办（<3 KB，不打脚本）→ 预览单项（加 --show 看完整脚本）→ 确认后再执行单项
python -B -X utf8 scripts/hf.py fix --lang zh --target-repo <你的项目目录>
python -B -X utf8 scripts/hf.py fix <id> --lang zh --target-repo <你的项目目录>
python -B -X utf8 scripts/hf.py fix <id> --apply --lang zh --target-repo <你的项目目录>

# 3. 列出可回滚状态（不依赖 plan 或 --target-repo）→ 预览 → 执行回滚
python -B -X utf8 scripts/hf.py undo --lang zh
python -B -X utf8 scripts/hf.py undo <id> --apply --lang zh
```

> 尚无 Python 3.10+？先跑纯 PowerShell 零写预检：`powershell.exe -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File .agents/skills/windows-agent-preflight/scripts/preflight.ps1`（旧命令 `diagnose` / `plan` / `verify` 均保留为别名）。

## 交给本机 AI 执行（兼容 PowerShell 5.1，无 `&&`）

```text
请使用 https://github.com/EarthSeek/harness-foundry 检查并按我确认的条目优化本机 AI Agent 环境：
1. 若本机尚无仓库，分两条命令克隆并先读 `llms.txt`：
   git clone https://github.com/EarthSeek/harness-foundry.git
   cd harness-foundry
2. 依次运行只读命令 `python -B -X utf8 scripts/hf.py check --lang zh` 与 `python -B -X utf8 scripts/hf.py fix --lang zh`，汇报待办清单后暂停。
3. 仅对我明确同意的单个 `<id>` 运行 `python -B -X utf8 scripts/hf.py fix <id> --apply --lang zh`（严禁未经同意加 `--apply`）；如需回滚用 `undo <id> --apply`。
```

## 首要实证：步骤 1（P0）Shell 沙箱止血

![步骤 1 优化前后对比](assets/charts/zh/step1_shell.svg)

## 安全承诺

- **默认严格零写入**：`check`、不带 `--apply` 的 `fix` 与 `undo`（及 `usage_baseline.py`）均零落盘、零冷启 WSL、零凭据输出，由双系统 CI `sys.addaudithook`（冷缓存 `-B`）强制拦截。
- **拒绝静默提权与误覆盖**：需管理员或人工确认的项 `--apply` 一律拒绝执行；已有 `.hf-bak` 不被误用，回滚前校验 SHA-256，用户改过的文件跳过不动并保留备份。
- **双 OS 零跳过 CI**：每次推送在 Linux + Windows（含 PowerShell 5.1 与 pwsh 7）跑完仓库校验、7 份 Schema、真实 OS 沙箱测试与 `check → fix --apply → undo --apply` 还原实测。

## 文档导航

| 主题 | 入口 |
|---|---|
| **分步优化说明、实证表、口径声明、七端表与 WSL2 对比图** | [`docs/OPTIMIZATION_GUIDE.md`](docs/OPTIMIZATION_GUIDE.md) |
| **报错 / 乱码 / 沙箱拒绝速查** | [`docs/TROUBLESHOOTING.md`](docs/TROUBLESHOOTING.md) |
| **复制 `<100` 行 `AGENTS.md` 模板与 Shell 红线** | [`docs/AGENT_RULES_AND_CONSTRAINTS.md`](docs/AGENT_RULES_AND_CONSTRAINTS.md) |
| **自动化引擎、Skills、Schema 与双 OS CI** | [`docs/AUTOMATION_AND_STANDARDS.md`](docs/AUTOMATION_AND_STANDARDS.md) |
| **按需附加工具（家庭版 Hyper-V / WSL2 Antigravity 哨兵）** | [`extras/hyperv-home/`](extras/hyperv-home/README.md) · [`extras/wsl-agy/`](extras/wsl-agy/README.md) |
| **提示词库 / 7 端专页 / 证据台账 / 贡献** | [`docs/AGENT_SELF_AUDIT_PROMPT.md`](docs/AGENT_SELF_AUDIT_PROMPT.md) · [`docs/harnesses/README.md`](docs/harnesses/README.md) · [`research/EVIDENCE_LEDGER.md`](research/EVIDENCE_LEDGER.md) · [`CONTRIBUTING.md`](CONTRIBUTING.md) |
