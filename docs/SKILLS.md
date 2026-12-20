# 跨 Harness 可复用 Agent Skills 指南

本项目遵循 **Agent Skills 开放标准（[`agentskills.io`](https://agentskills.io)，Linux Foundation AAIF）**，将经过本机与团队实证的高效执行经验**渐进沉淀**为仓库内单一事实源 `.agents/skills/`（决策依据见 [`ADR-005`](decisions/ADR-005-cross-harness-agent-skills-standard.md)）。

> **核心纪律**：公共能力只写一份；仅在存在真实差异时通过同一 Skill 内的条件段落或 `references/` 做轻量适配；**未经实证不入库、不预造复杂体系**。

---

## 一、七款 Harness 发现路径与零复制复用矩阵

| Harness | 项目级原生发现路径 | 用户级全局路径 | 一手核实来源 | 零复制复用方式 |
|---|---|---|---|---|
| **OpenAI Codex** | **`.agents/skills/`**（原生） | `~/.agents/skills/`、`~/.codex/skills/` | 官方 Codex Skills 文档（A） | 仓库内开箱即用；全局用 `npx skills` 或 NTFS Junction |
| **Google Antigravity** | **`.agents/skills/`**（原生） | `~/.gemini/config/skills/` | 内置 `agy-customizations/SKILL.md`（A） | 仓库内开箱即用；全局用 NTFS Junction 映射 |
| **DeepSeek Harness (DSH)** | **`.agents/skills/`**、`.dsh/skills/`（原生） | `~/.agents/skills/`、`~/.dsh/skills/` | 本地源码 `dsh-skill-filesystem/lib/index.js`（A） | 仓库内与 `~/.agents/skills/` 均开箱即用 |
| **OpenCode** | **`.agents/skills/`**（原生） | `~/.agents/skills/` | 本机 OpenCode Desktop `2.5.1` 实机自然语言触发验证（C+） | 共享 `~/.agents/skills/` NTFS Junction，零重复挂载 |
| **Anthropic Claude Code** | `.claude/skills/`（生态兼容 `.agents/skills`） | `~/.claude/skills/` | 官方 Claude Code Skills 文档（A） | 优先 `npx skills add`，或 Windows NTFS Junction 指向单一源目录 |
| **智谱 ZCode** | `.zcode/skills/` | `~/.zcode/skills/` | ZCode 官方文档（A） | Windows NTFS Junction 指向单一源目录 |
| **腾讯 WorkBuddy / CodeBuddy** | `.workbuddy/skills/`（Desktop `5.12+` 实测） / `.codebuddy/skills/`（CLI） | `~/.workbuddy/skills/`（Desktop 实测） / `~/.codebuddy/skills/`（CLI） | 本机 `5.12.3` 实机目录核查 + 官方文档（A） | Windows NTFS Junction 指向单一源目录（本机已实测挂载） |

### Windows 免管理员零复制复用方案（已在本机 7 端 + 双 WSL2 发行版实测验证）

在默认未开启“开发者模式”的 Windows 11 上，非管理员执行 `New-Item -ItemType SymbolicLink` 会报权限拒绝，但 **NTFS 目录联接（Junction）无需管理员权限且对全部七款 Harness 透明**（本机已实测通过免管理员 Junction 将 4 项实证 Skill 零复制挂载至 `%USERPROFILE%\.agents\skills` [Codex+DSH+OpenCode]、`~/.gemini/config/skills` [Antigravity]、`~/.workbuddy/skills` [WorkBuddy 5.12.3]、`~/.zcode/skills` [ZCode 4.1.2，运行时未验证]、`~/.claude/skills` [Claude Code 静态] 五大用户根目录，并经 Node `fs` 验证 DSH `dsh-skill-filesystem` 可无错穿透联接解析 `SKILL.md` 且在 OpenCode 实时会话中自然语言触发通过；WSL2 侧 `Ubuntu` 26.04 `dev` 用户亦同步就绪 `~/.agents/skills/` 与 `~/.gemini/config/skills/`）：

```powershell
# 示例：将仓库中经验证的 Skill 零复制映射到任意 Harness 的全局技能目录（无需管理员权限）
$repo = '<path-to-harness-foundry>'   # 替换为你的本地克隆路径
$src = Join-Path $repo '.agents\skills\windows-agent-preflight'
$dst = Join-Path $env:USERPROFILE '.agents\skills\windows-agent-preflight'   # 按需替换为 .claude\skills / .gemini\config\skills / .zcode\skills / .workbuddy\skills
New-Item -ItemType Directory -Path (Split-Path $dst) -Force | Out-Null
New-Item -ItemType Junction -Path $dst -Target $src
```

> 若已安装 Node.js 并从远端仓库直接分发，可直接复用成熟上游 CLI：**`npx skills add EarthSeek/harness-foundry`**（[`vercel-labs/skills`](https://github.com/vercel-labs/skills)）。卸载联接时请用 `[System.IO.Directory]::Delete($dst)`（仅删联接本身，不删源目录）。

---

## 二、当前已验证沉淀的 Skills 清单（随研究进展渐进扩充）

| Skill 名称 | 路径 | 来源阶段与实证依据 | 解决的核心问题 |
|---|---|---|---|
| **`windows-agent-preflight`** (`v1.1`) | [`.agents/skills/windows-agent-preflight/SKILL.md`](../.agents/skills/windows-agent-preflight/SKILL.md) | Stage A + 跨 Harness 复核修正（P1-5） | 零写入、零凭证泄露、零服务启动完成 Windows 工作站只读体检；非仓库目录自包含运行、双口径对比宿主 PATH 与注册表 PATH、支持 `ConstrainedLanguage` 与 `-Format kv`，并将 `wsl -l -v` 限制精确限定于被动体检 |
| **`wsl2-agent-preflight`** (`v1.0`) | [`.agents/skills/wsl2-agent-preflight/SKILL.md`](../.agents/skills/wsl2-agent-preflight/SKILL.md) | Stage B — WSL2 公共基础环境与双轨实证（[`wsl2-foundation/README.md`](wsl2-foundation/README.md)） | 零写入诊断 WSL2 发行版 `/mnt/` Windows PATH 污染（实测拖慢 31.6×）、9P 错置风险、`bwrap`/`socat` 沙箱、`inotify` 上限与 POSIX 工具链缺口 |
| **`windows-wsl-dual-track-routing`** (`v1.1`) | [`.agents/skills/windows-wsl-dual-track-routing/SKILL.md`](../.agents/skills/windows-wsl-dual-track-routing/SKILL.md) | Stage D + `2.38.0`/`2.42.0` 二次复发实证（[`WINDOWS_GUI_WSL2_BACKEND_STUDY.md`](WINDOWS_GUI_WSL2_BACKEND_STUDY.md)） | 指导项目在 Windows NTFS 与 WSL2 `ext4` 间路由、规避 Ubuntu `ssh.socket`/冷启/`wslrelay` OAuth 撞车及升级后 15 分钟 `language_server` 单流超时（含 `2.42+` 动态 `/releases` 预热与 `wsl.exe` UTF-16LE stderr 处理）、以及 WAL 安全无唤醒对接 CC Switch |
| **`windows-agent-toolchain-remediation`** (`v2.0`) | [`.agents/skills/windows-agent-toolchain-remediation/SKILL.md`](../.agents/skills/windows-agent-toolchain-remediation/SKILL.md) | 跨 Harness 工具链/ACL/安全边界实证闭环与 `ADR-008` 加固升级（R-01/OPT-1/OPT-2） | 提供 `ConstrainedLanguage` 安全的行式 `k=v` 只读审计（`scripts/audit.ps1`，含非管理员写权与 AppContainer RX 检测）、按 `C:\Program Files\` 模板断继承加固的 `-Approve` 修复器（`scripts/apply.ps1`）、声明式期望状态收敛（[`scripts/reconcile.py`](../scripts/reconcile.py)）及七端安全边界参考（[`cross-harness-security-boundaries.md`](../.agents/skills/windows-agent-toolchain-remediation/references/cross-harness-security-boundaries.md)，明确标注 ZCode 未验证） |

---

## 三、后续渐进沉淀准入条件（非预设清单）

后续在长期实战与团队多机演进过程中，仅当某项实践同时满足以下 3 条时才提炼为新 Skill：
1. **已有实证支撑**（A/B 级一手资料或本机可复现定量实测，且未违反不降模型/不降安全红线）；
2. **高频可复用**（跨任务、跨成员或跨 Harness 反复需要，而非一次性机器配置）；
3. **最小可执行验证**（正文保持精简 `<300` 行，关键步骤附带明确的验证命令或零副作用辅助脚本）。
