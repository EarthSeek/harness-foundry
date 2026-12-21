# 发给本机 AI Agent 的场景化提示词库 / Copy-Paste Prompt Library for Local AI Agents

> **把本仓库真正用起来的最快方式**：不用手工翻 20 份文档，直接按你的诉求从下方 **5 个场景**里复制 1 段话，发给你正在使用的任意 AI 编程 Agent（**OpenAI Codex / DeepSeek Harness (DSH) / 腾讯 WorkBuddy / Google Antigravity / OpenCode / 智谱 ZCode / Anthropic Claude Code / Cursor**）。
>
> 所有命令均内置 **PowerShell 5.1 兼容（绝不使用 `&&`）** 与 **Python `-B -X utf8`（严格零字节码写入、强制 UTF-8）**，并包含无联网时的 `git clone` 兜底。

---

## 场景 1（推荐首选）：全流程逐步优化 + 每步即时前后对比图

适合首次使用本仓库、希望 AI 先做完整摸底再逐项征求你批准并当场验证前后提速效果的用户。

### 简体中文

```text
请根据开源仓库 https://github.com/EarthSeek/harness-foundry 优化我这台电脑的 AI Agent 执行环境：
1. 若本机尚无该仓库，请分两条命令执行（兼容 PowerShell 5.1，勿用 &&）：
   git clone https://github.com/EarthSeek/harness-foundry.git
   cd harness-foundry
   随后先读根目录 `llms.txt`。
2. 第一阶段（严格只读摸底，不改任何宿主机配置）：运行 `python -B -X utf8 scripts/audit.py --phase baseline --lang zh --out ./local-audit/baseline.json`，向我汇报本机已识别的 Harness、优化前基线摘要以及按 P0 → L1 → L2 → L3 排序的待优化清单，然后**暂停并等我勾选批准**。
   硬红线：未经我明确批准严禁改宿主机配置/PATH/注册表；不降模型、不降思考强度、不关沙箱/Defender；不打印任何密钥、Token 或个人用户名。
3. 第二阶段（逐项落地 + 当场出对比图）：按我批准的顺序每次只做 1 步；每完成 1 步先给出备份与精确回滚命令，并立即运行 `python -B -X utf8 scripts/audit.py --phase step --step <步骤编号> --baseline ./local-audit/baseline.json --lang zh`，向我展示该步的「优化前 vs 优化后」对比表格、比例条形图和对比图路径，确认后再推进下一步。
4. 第三阶段（全景总结）：全部批准步骤完成后，运行 `python -B -X utf8 scripts/audit.py --phase summary --baseline ./local-audit/baseline.json --lang zh` 输出最终总结对比报告。
```

### English

```text
Please optimize my Windows / WSL2 AI coding agent environment using https://github.com/EarthSeek/harness-foundry:
1. If the repo is not yet on disk, run these as two separate commands (for PowerShell 5.1 compatibility, do NOT use &&):
   git clone https://github.com/EarthSeek/harness-foundry.git
   cd harness-foundry
   Then read `llms.txt` first.
2. Phase 1 (strictly read-only host audit, zero host config changes): run `python -B -X utf8 scripts/audit.py --phase baseline --lang en --out ./local-audit/baseline.json`. Show me the detected Harnesses, Before Baseline summary, and prioritized plan (P0 -> L1 -> L2 -> L3), then STOP and ask which steps I approve.
   Hard guardrails: never modify host configs/PATH/registry without explicit approval; never downgrade model tier, reasoning effort, OS sandboxes, or Defender; never print secrets, tokens, or personal usernames.
3. Phase 2 (step-by-step + immediate visual proof): apply ONE approved step at a time (with backup + rollback command), then immediately run `python -B -X utf8 scripts/audit.py --phase step --step <STEP_ID> --baseline ./local-audit/baseline.json --lang en` and display its Before-vs-After table, bar visual, and SVG path before moving on.
4. Phase 3 (executive summary): after all approved steps finish, run `python -B -X utf8 scripts/audit.py --phase summary --baseline ./local-audit/baseline.json --lang en` and present the final Before-vs-After report.
```

---

## 场景 2（最保守）：60 秒严格零写入只读体检

适合先看看本机有没有坑、**连 `./local-audit` 和 `.pyc` 都不想落盘**的用户。

### 简体中文

```text
请用 https://github.com/EarthSeek/harness-foundry 对我这台电脑做一次【严格零写入】只读体检（不改任何配置、不写任何文件、不冷启已停止的 WSL）：
若仓库不在本地请先克隆进入目录并阅读 `llms.txt`，然后依次分条运行：
1. `python -B -X utf8 scripts/audit.py --phase baseline --lang zh --stdout-only`
2. `python -B -X utf8 scripts/reconcile.py --mode plan`
3. `python -B -X utf8 scripts/sentinel.py --once`
请把发现拆成「P0 阻断 / 宿主机真实缺陷 / 可选布局差异」三类汇报给我，不要做任何修改。
```

### English

```text
Please run a STRICTLY ZERO-WRITE read-only audit of my workstation using https://github.com/EarthSeek/harness-foundry (zero file writes, zero host mutations, zero WSL cold-starts):
Clone the repo if missing, read `llms.txt`, then run these three commands separately:
1. `python -B -X utf8 scripts/audit.py --phase baseline --lang en --stdout-only`
2. `python -B -X utf8 scripts/reconcile.py --mode plan`
3. `python -B -X utf8 scripts/sentinel.py --once`
Summarize findings grouped into P0 Blockers, Host Defects, and Optional Layout Differences — do NOT modify anything.
```

---

## 场景 3（直击痛点）：只修我常用的某一款 Harness

将 `<HARNESS>` 替换为 `codex` / `antigravity` / `deepseek-harness` / `workbuddy` / `opencode` / `zcode` / `claude-code` 之一。

### 简体中文

```text
请基于 https://github.com/EarthSeek/harness-foundry，仅针对我当前使用的 <HARNESS> 做一次定向诊断与优化：
1. 阅读 `llms.txt`、`docs/harnesses/<HARNESS>.md` 以及 `data/playbooks/optimization-playbooks.json` 中对应条目。
2. 先只读运行 `python -B -X utf8 scripts/audit.py --phase baseline --lang zh --stdout-only` 与 `python -B -X utf8 scripts/reconcile.py --mode plan`。
3. 只列出与 <HARNESS> 直接相关的真实问题、修复方案（含备份与回滚命令），等我确认后再执行。
```

### English

```text
Using https://github.com/EarthSeek/harness-foundry, audit and optimize ONLY my <HARNESS> setup:
1. Read `llms.txt`, `docs/harnesses/<HARNESS>.md`, and the matching entries in `data/playbooks/optimization-playbooks.json`.
2. Run read-only probes first: `python -B -X utf8 scripts/audit.py --phase baseline --lang en --stdout-only` and `python -B -X utf8 scripts/reconcile.py --mode plan`.
3. Present only issues relevant to <HARNESS> with backup and rollback steps, and wait for my approval before applying changes.
```

---

## 场景 4（WSL2 双轨进阶）：Windows GUI + WSL2 隔离体检与提速

适合同时使用 Windows 原生桌面端与 WSL2 Linux 后端的用户（严格保护现有发行版、默认绝不冷启已停止实例）。

### 简体中文

```text
请阅读 https://github.com/EarthSeek/harness-foundry 中的 `.agents/skills/windows-wsl-dual-track-routing/SKILL.md` 与 `.agents/skills/wsl2-agent-preflight/SKILL.md`：
1. 先只读检查当前正在运行的 WSL2 发行版（严禁冷启已停止实例），以及 `%USERPROFILE%\.wslconfig` 与对应发行版的 `/etc/wsl.conf`、`ext4` 工作区、`/mnt/` PATH 污染和 `rg/fd/uv/bwrap/inotify` 状态。
2. 给出保留 Windows 桌面 GUI 体验、不破坏现有隔离边界的最小化改进方案，等我确认后再执行。
```

### English

```text
Read `.agents/skills/windows-wsl-dual-track-routing/SKILL.md` and `.agents/skills/wsl2-agent-preflight/SKILL.md` from https://github.com/EarthSeek/harness-foundry:
1. Passively audit ONLY currently running WSL2 distros (never cold-start stopped distros), `%USERPROFILE%\.wslconfig`, `/etc/wsl.conf`, `ext4` vs `/mnt/` usage, PATH pollution, and native `rg/fd/uv/bwrap/inotify` readiness.
2. Propose minimal, reversible improvements that preserve native Windows GUI workflows and distro isolation, and wait for my approval before applying anything.
```

---

## 场景 5（提 Issue / 求助专用）：一键生成零隐私脱敏诊断包

准备去 [GitHub Issues](https://github.com/EarthSeek/harness-foundry/issues/new/choose) 反馈问题或寻求协助前，先让 AI 跑这段命令生成干净的脱敏报告：

### 简体中文 / English

```text
请帮我生成一份可直接安全粘贴到 https://github.com/EarthSeek/harness-foundry GitHub Issue 的零隐私诊断摘要：
1. 依次只读运行（不写任何文件）：
   python -B -X utf8 scripts/audit.py --phase baseline --lang en --stdout-only
   python -B -X utf8 scripts/reconcile.py --mode plan
2. 复查输出，确认已彻底清除真实用户名、主机名、私人项目路径、自定义 WSL 发行版名、Token 或 API Key，按「OS/Shell 版本 + 命中问题 + 脱敏日志」格式整理给我。
```

---

## AI 跑偏时的 4 条一句话纠偏指令 / Quick Recovery Prompts

| 遇到什么情况 | 直接回复你本机 AI 的一句话 |
|---|---|
| AI 没等你确认就准备改配置/跑管理员命令 | `请立即暂停：先只做只读基线摸底，列出 P0→L3 方案、备份与回滚命令，等我逐项批准后再执行。` |
| AI 在 Windows PowerShell 5.1 里写了 `&&` 报错 | `当前是 Windows PowerShell 5.1，不支持 &&，请把命令拆成独立行依次执行。` |
| 本机还没装 Python 3.10+ 或 `python` 指向坏 stub | `请先用 PowerShell 跑 .agents/skills/windows-agent-preflight/scripts/preflight.ps1 排查环境，并用 winget/uv 装好独立 Python 后再跑 scripts/audit.py。` |
| AI 建议关闭 Defender、关闭沙箱或降级模型省钱 | `严禁关闭 Defender/系统沙箱或降级模型/思考强度，请按 harness-foundry 的非降级原则只优化工具链、ACL、缓存与上下文噪音。` |
