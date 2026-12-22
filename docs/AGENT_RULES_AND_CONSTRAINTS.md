# AI Rules & High-Frequency Guardrails Hub / AI 规则与高频约束入口

> **实证口径说明**：精简指令文件防毒化原则基于多源大样本研究（`EV-T05`：冗长自动生成规则反增 20%–23% 成本）；本仓另留有一组 `n=1` 单对多变量实测记录（[`codex-ab-token-runs.json`](../data/comparisons/codex-ab-token-runs.json)，同时改动了 380 行过时规则与含 `web/dist`/`vendor` 排除的测试专用 `.ripgreprc`，且 Codex 单条输出存在 10,000 token 截断），仅作排雷案例参考，**不作为通用 Token 降幅承诺**。

---

## 1. 可直接复制的极简仓库规范模板（`<100` 行）

仓库根目录只维护 **1 份 `AGENTS.md`** + **1 行 `CLAUDE.md`（内容仅 `@AGENTS.md`）**。**严禁**再建重复的 `GEMINI.md` 或 `CODEBUDDY.md`（会导致部分 Harness 双重加载或跳过 `AGENTS.md`）。

### 简体中文极简版（可直接粘贴为项目根 `AGENTS.md`）

```markdown
# AGENTS.md

1. 事实优先：若任何文档或历史结论与代码实际实现或真实命令输出冲突，一律以代码与真实实测为准；未实测不得宣称通过。
2. 工具优先：读/改/搜优先使用内置 Read/Edit/Grep/Glob；命令行检索优先 `rg` 与 `fd`，禁止手写 `Get-ChildItem -Recurse` 或 `Select-String`。
3. Shell 与编码纪律：
   - 确认当前 Shell（PowerShell 5.1 / pwsh 7 / Git Bash / WSL）再写命令，绝不混用语法；
   - Windows PowerShell 5.1 严禁使用 `&&`/`||`/heredoc，读 UTF-8 须显式 `-Encoding UTF8`；
   - 无头 `pwsh -NoProfile` 输出中文时前缀 `[Console]::OutputEncoding=[Text.Encoding]::UTF8;` 或改用 `python -B -X utf8`；
   - 修改非纯 ASCII 源码禁 `Get-Content`/`Set-Content`，批量变更用单次 `python -B -X utf8` 脚本。
4. 缓存与效率纪律：只读探测按需合批；未变文件不重复整读；单测先跑最小受影响用例；任务中途不随意切模型、不热插拔 MCP，失败回溯优先 `/rewind`。
5. 安全与可逆红线：未经确认不改宿主机持久配置；写入前备份并保留回滚命令；禁后台静默递归删除（`rm -rf`、`rmdir /s /q`、`Remove-Item -Recurse -Force`）；严禁输出密钥、Token 或个人隐私。
```

### English Minimal Template (`AGENTS.md`)

```markdown
# AGENTS.md

1. Facts Over Docs: Live code and real command output always override stale docs; never claim unverified passes.
2. Tool Priority: Prefer built-in Read/Edit/Grep/Glob; use `rg` and `fd` for CLI search (never `Get-ChildItem -Recurse` or `Select-String`).
3. Shell & Encoding Hygiene:
   - Never mix PowerShell and Bash syntax; never use `&&`/`||` in Windows PowerShell 5.1;
   - Always pass `-Encoding UTF8` in PS 5.1 and `-B -X utf8` for read-only Python scripts;
   - In headless `-NoProfile` `pwsh` pipes on non-UTF-8 Windows, prepend `[Console]::OutputEncoding=[Text.Encoding]::UTF8;` before CJK stdout.
4. Prompt-Cache & Test Discipline: Batch read-only probes; never re-read unchanged files; run minimal targeted tests first; avoid mid-task model/MCP churn (use `/rewind` on dead ends).
5. Safety & Reversibility: Never mutate host persistent configs without approval; back up before mutating and emit rollback commands; never run silent recursive deletes or print secrets/PII.
```

---

## 2. Windows 高频执行陷阱速查（4 种 Shell 与工具边界）

| 场景 | 易错写法 | 正确做法 |
|---|---|---|
| **Windows PowerShell 5.1** | `git clone ... && cd ...` | 分成两条独立命令执行（PS 5.1 不支持 `&&`） |
| **Windows `cmd.exe` `.bat` 脚本** | 在 `if (...)` 块里写带 `)` 的 `echo` 或 `%ERRORLEVEL%` | 全部改为 `if not ... goto :label`，顶层捕获 `set "RC=%ERRORLEVEL%"` 并保存为 **CRLF** |
| **无头 `pwsh -NoProfile`（如 OpenCode）** | 依赖 `$PROFILE`、`LC_ALL=C.UTF-8` 或 `HKCU\Console\CodePage` | 均无效（实测回落 `gb2312`）；显式设 `[Console]::OutputEncoding=[Text.Encoding]::UTF8;` 或用 `python -B -X utf8` |
| **Electron `.cmd` `node` shim** | `node -e "console.log(a\|\|b)"` | `cmd.exe` 二次解析 `\|`/`\|\|`；改写临时 `.mjs` 文件、显式调独立 `node.exe` 或改用 `python -c` |
| **Codex Windows 沙箱内 Git** | 默认 `git status` 刷 `fsmonitor_ipc__send_query` 红字 | 单次加 `-c core.fsmonitor=false`，或对 Codex 主力仓设 repo-local `core.fsmonitor=false`（保留 `untrackedCache=true`） |
| **非交互 `winget install`** | `winget install BurntSushi.ripgrep.MSVC` | 务必附加 `--accept-source-agreements --accept-package-agreements` 防新机挂死等待交互确认 |

---

## 3. P3 严禁反模式（经大样本实证，绝不踩坑）

1. **不作为通用方案引入有损 CLI 输出压缩代理（RTK-ML / Headroom / RTK）**：PointFive（`arXiv:2607.12161`）实测 `RTK-ML` 净费用反涨 `+6.8%`、`Headroom` 反涨 `+48.4%`，原版 `RTK` 仅 `-2.7%` 且统计不显著（置信区间跨零，`EV-T01`～`EV-T03`）。
2. **建议为 `rg` 配置 `--max-columns=150 --max-columns-preview`（同时配合 `.gitignore` 排除构建产物目录）**：可避免单条压缩文件匹配产生数百 KB 原始终端输出（即便 Codex 会在送模前做约 10,000 token / 40 KB 截断，提前限行宽仍可减少截断前噪音与有效匹配丢失）；预览标记会明确提示截断而非静默丢信息。
3. **禁止降级优化**：不降模型等级、不降思考强度、不关 Windows Defender、不以 `danger-full-access` 绕过沙箱报错。
4. **延伸入口**：多 Agent 协作分工见 [AGENT_COLLABORATION_SYSTEM.md](AGENT_COLLABORATION_SYSTEM.md)；5 场景一键提示词见 [AGENT_SELF_AUDIT_PROMPT.md](AGENT_SELF_AUDIT_PROMPT.md)。
