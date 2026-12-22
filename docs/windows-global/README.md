# 主线一：Windows 全局优化方案（L1 必做 / L2 可选 / L3 进阶）

本主线汇总跨六款 Harness 通用的 Windows 执行层优化、只读清点规范、极简执行守则与反模式排雷。每项均绑定 [`EVIDENCE_LEDGER.md`](../../research/EVIDENCE_LEDGER.md) 证据编号；详细采集白名单与实验协议见 [`VALIDATION_PLAN.md`](../VALIDATION_PLAN.md)。

> **当前状态说明**：本主线 L1 必做项及多盘 `UV_CACHE_DIR`、Git `longpaths`/`quotepath` 已于 2026-12-07 在本机完成受控可逆落地并闭环验证（详见 [`PHASE2_ROLLOUT_LOG.md`](../PHASE2_ROLLOUT_LOG.md) 与 [`PHASE3A_EMPIRICAL_REPORT.md`](../PHASE3A_EMPIRICAL_REPORT.md)），配套只读体检已沉淀为可复用 Skill [`.agents/skills/windows-agent-preflight`](../../.agents/skills/windows-agent-preflight/SKILL.md)；WSL2 公共基础环境与跨 OS 实证对照详见 [`docs/wsl2-foundation/README.md`](../wsl2-foundation/README.md)。所有系统级全局调整在落地前均须**先记录原值与作用域**，回退时按原值还原。

---

## L1 必做（Baseline：低风险、保留 Windows 原生体验与核心红线）

### 1. 动手前必做：Phase 1 纯被动清点（零副作用、零凭证输出）
对应证据：`EV-G01`、`EV-G03`、`EV-G04`、`EV-G06`、`EV-PS03`、`EV-PS04`、`EV-G07`  
严格按 [`VALIDATION_PLAN.md`](../VALIDATION_PLAN.md) **Bucket B1** 执行，**不加载用户 Profile、不启动任何本地服务或新会话、不执行 `git config --global --list` 或通配环境变量打印**：
1. OS 基线：Win11 Build / UBR 与累计更新月份；
2. PowerShell 静态清点：`Get-Command pwsh, powershell -All` 候选路径（占位符化）、包注册/安装元数据判别安装形态、`$PROFILE` 存在性（**不执行加载计时**；当前进程 `$PSVersionTable` 仅标记当前进程）；
3. `Get-ExecutionPolicy -List` 原值与作用域；
4. `where.exe bash` 顺序、`$env:USERPROFILE` 仅记 `ascii_only: true/false`、`rg`/`fd`/`uv`/`git` 静态路径与版本；
5. Git 仅查 `core.fsmonitor`/`core.untrackedCache`/`core.fscache` 三键原值与作用域；
6. 环境变量仅查白名单（`PYTHONUTF8`、`PYTHONIOENCODING`、`RIPGREP_CONFIG_PATH`、`HTTP_PROXY`/`HTTPS_PROXY`/`ALL_PROXY`/`NO_PROXY` **仅记 `set`/`unset`** 及显式指定的 Harness 变量）；
7. 六款 Harness 与 WSL2 的静态元数据及白名单配置状态（缺失统一记 `not_installed` / `unreadable` / `not_tested` / `unknown`）。

> 涉及执行用户 Profile 计时、沙箱探测或打开交互会话的主动验证均划归 **Bucket B2（Phase 1.5 授权后）**，严禁混入被动清点。

### 2. 五项零插件 Windows 全局基础配置（Phase 2 核对原值后实施）
全部使用 Windows / 成熟开源工具原生功能；实施前请评估对本机现有非 Agent 脚本的影响并保存原值：

| 项目 | 变更内容 | 关联证据 ID | 验证与按原值回退要点 |
|---|---|---|---|
| **G-L1-1 Python UTF-8 锁定** | 用户级变量设 `PYTHONUTF8=1`、`PYTHONIOENCODING=utf-8`（先确认无强依赖旧 ANSI 的遗留 Python 脚本） | `EV-G03` | 验：`python -c "import sys; print(sys.flags.utf8_mode, sys.stdout.encoding)"` 输出 `1 utf-8`；退：恢复原值（原未设则置空）重启终端 |
| **G-L1-2 现代搜索工具进 PATH** | 安装 `ripgrep` (`rg`) 与 `fd` 进系统 PATH（如 `winget install BurntSushi.ripgrep.MSVC sharkdp.fd`） | `EV-G01` | 验：`Get-Command rg, fd` 返回有效路径；退：卸载新增包并确认原 PATH 不受影响 |
| **G-L1-3 全局 `.ripgreprc` 防爆上下文** | 新建或合并 `%USERPROFILE%\.ripgreprc`（`--max-columns=150`、`--max-columns-preview`、`--smart-case`，科研长行可放宽）并设 `RIPGREP_CONFIG_PATH`（注意可能影响依赖完整行输出的现有脚本） | `EV-G02` | 验：对超长行文件跑 `rg` 出现省略提示；退：恢复原配置与变量原值（原未设则删除文件并置空） |
| **G-L1-4 CurrentUser 本地脚本策略** | 仅当 `Get-ExecutionPolicy -List` 导致本地 `.ps1` 被拦截时，执行 `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` | `EV-G04` | 验：`Get-ExecutionPolicy -Scope CurrentUser` 为 `RemoteSigned`；退：还原为修改前记录的原策略值（原为 `Undefined` 时设回 `Undefined`） |
| **G-L1-5 Git 原生状态缓存与编码/长路径** | 针对 `core.fsmonitor`、`core.untrackedCache`、`core.fscache`、`core.longpaths` 设为 `true`，`core.quotepath` 设为 `false`（消除中文路径八进制转义，先记录原值与作用域） | `EV-G05` | 验：`git status` 正常显示中文路径且大仓提速；退：逐键还原原值（原未设则 `--unset`） |

### 3. CC Switch 已知缺陷排查与处理（严格拆分体检与实施）
对应证据：`EV-G07`（仅对已安装 CC Switch 的机器适用）
- **步骤 A（Phase 1 纯被动体检，零写入）**：仅静态检查 `%USERPROFILE%\.cc-switch\settings.json` 是否存在，并仅提取两项布尔状态：`sessionAutoSyncEnabled` 是否为 `true`、`claudeConfigDir` 是否包含 `\\wsl.localhost`（禁止读取/打印任何 API key、OAuth token 或账号 URL）。
- **步骤 B（Phase 2 命中后的实施动作，需授权）**：
  - 若 `sessionAutoSyncEnabled` 为 `true` 且存在大量 Codex JSONL 日志，将其改为 `false`（规避 `#9719` 持续 ~90% 单核 CPU）；
  - 若 `claudeConfigDir` 指向 `\\wsl.localhost\...`，将其迁回本机路径（规避 `#6975` 周期唤醒 VmmemWSL）；
  - 优先采用免代理直读本地 JSONL 日志 + 轻量托盘模式，避免开启高风险 Codex OAuth 反代接管（`#3784` 与账号风控），且严禁跨 Windows/WSL2 9P 并发读写同一 SQLite WAL 数据库（`#8205`）。

### 4. 极简跨 Agent 用户级全局执行守则（实用精简示例）
对应证据：`EV-T01`、`EV-T04`、`EV-T05`、`EV-T06`  
原则：**用户级全局文件保持极简（以下为实用精简示例，并非跨工具最优字数证明）只放跨项目防试错硬规则；仓库级 `AGENTS.md` 严格 `<100 行`（维护约束）只放项目专属契约**，杜绝 `/init` 自动堆砌引发的过度校验成本，且严守“不降模型等级与思考强度”红线。

```markdown
# Windows 高效执行守则
1. 事实优先：若任何文档/规则与当前代码库或命令实测输出冲突，一律以代码实际实现与真实输出为准。
2. 工具优先级：读/改/搜文件优先内置 Read/Edit/MultiEdit/apply_patch/Grep/LSP；命令行检索优先 rg 和 fd，禁手写 Get-ChildItem -Recurse 或 Select-String。
3. 规避 Shell 与编码陷阱：执行前确认当前 Shell（PowerShell 或 Bash），不混用语法；在 PS 5.1 中禁写 &&/||/heredoc，也禁以 Get-Content/Set-Content 修改非纯 ASCII 源码；超过 5 个文件的批量清洗/正则替换统一用单次 `python -X utf8` 脚本完成。
4. 抑制重复调用与缓存击穿：只读探测可合批但不把易失败试探挂在 `;` 链尾；未变文件不重复整读；单测仅跑最小受影响用例；任务中途不随意切模型、不降思考强度、不热插拔 MCP；失败回溯优先 `/rewind`。
5. 安全与诚实：禁后台静默递归删除（rmdir /s /q、Remove-Item -Recurse -Force、rm -rf），一切失败与文件改动如实报告。
```

**六端放置与防冲突规则（`EV-T06`）**：
- Codex：`%USERPROFILE%\.codex\AGENTS.md`（同级若有 `AGENTS.override.md` 会完全覆盖而非合并；上限 32,768 字节）
- Antigravity：`%USERPROFILE%\.gemini\AGENTS.md`（**切勿同目录放重复 `GEMINI.md`**，会双重加载挤占 20K 预算）
- Claude Code：`%USERPROFILE%\.claude\CLAUDE.md`（项目根同时有 `CLAUDE.md` 与 `AGENTS.md` 时须用 `@AGENTS.md` 导入，否则静默忽略 `AGENTS.md`）
- ZCode：`%USERPROFILE%\.zcode\AGENTS.md`（仅读全局与工作区根两份，不扫子目录、不展开 `@import`）
- WorkBuddy CLI：`%USERPROFILE%\.codebuddy\CODEBUDDY.md`（存在时优先于 `AGENTS.md`；建议设 `CODEBUDDY_DISABLE_PARENT_MEMORY=1`）
- DeepSeek Harness：工作区根目录 `AGENTS.md`（上限 65,536 字节；勿跨 `\\wsl.localhost` 加载）

### 5. PowerShell 团队兼容性基线：`7.6.10 LTS (MSI)` 推荐与 `7.7.0` 留用分支
对应证据：`EV-PS01`–`EV-PS05`；详见 [`ADR-003`](../decisions/ADR-003-powershell-7.6-vs-7.7-open-investigation.md)、[`powershell-7.6-vs-7.7.md`](../../research/topics/powershell-7.6-vs-7.7.md) 与 [`TEAM_UPGRADE_GUIDE.md`](../TEAM_UPGRADE_GUIDE.md)。
- **团队统一推荐基线**：优先使用官方 **`PowerShell-7.6.10-win-x64.msi`**（LTS 至 2028-11、修复 `CVE-2026-121675`、落盘 `C:\Program Files\PowerShell\7\` 标准 ACL 直接规避 Codex `elevated` 沙箱对每用户 MSIX 的 Error 5 拒绝访问；非声称 7.7 引擎变慢）；
- **留用 `7.7.0` 路径**：若保留 `7.7.0`，可升级 OS 至 `26100.9278+` 用 MXC，或使用官方 `7.7.0` self-contained ZIP 置于标准可读路径。

---

## L2 可选（Scenario-driven：按本机痛点与任务形态启用）

- **G-L2-1 系统 PATH 中 `Git\bin` 优先于 `System32`**（`EV-G06`、`EV-H06`）：仅在清点发现 `where.exe bash` 首位为 `C:\Windows\System32\bash.exe` 且明确触发相关工具故障时评估（需知裸 `bash` 会指向 Git Bash，调用 WSL 改用 `wsl`）。
- **G-L2-2 Windows 11 ReFS Dev Drive（受信任性能模式）**（`EV-G09`）：面向 Windows 原生小文件密集构建与包缓存（需 Win11 `22621.2338+`、≥50 GB；CoW 需 `24H2+`），对计算型 MSVC 收益小、对 WSL2 无效；**严禁 `/disallowAv`**。
- **G-L2-3 预装 `uv`（多盘注意同卷 `UV_CACHE_DIR`）、`ast-grep` 与按需 `sqlite3`**（`EV-T08`）：按语言栈选装；若常用代码仓位于 `D:` 等非系统盘，建议设用户级 `UV_CACHE_DIR=D:\.uv-cache` 以启用 NTFS 零拷贝硬链接（本机实测消除 `Failed to hardlink` 告警且单次安装提速 `1.52×`）。
- **G-L2-4 原生 PTC / Code Mode / REPL 与原生 LSP 试点**（`EV-T07`、`EV-T08`）：仅在旗舰模型处理大扇出批处理或大型重构时按 `VALIDATION_PLAN.md` 做小规模定标（单步简单查询禁用 PTC）。
- **G-L2-5 跨 OS 边界禁令**：Windows 原生沙箱模式严禁混挂 `\\wsl.localhost\...`（`EV-G08`）。

---

## L3 进阶（Power-user & Engineering Governance：多 Agent 并发与科研重负载）

- **G-L3-1 “算存同域 + 视图桥接” WSL2 双轨架构**（`EV-G08`）：重度 POSIX / 大仓库分析 / Python 科研计算将代码与数据置于 WSL2 ext4（`/home/<user>/repos`），在 WSL2 内以 `bubblewrap` 运行 Agent，按需用官方远程/Web 桥接保留桌面 UI。
- **G-L3-2 `.wslconfig` 按版本与负载条件调优**（`EV-G11`）：
  - 不设“统一 8–16 GB swap”或一刀切禁用开关（微软默认 swap 随宿主内存动态配置，且 `WSL#40420` 亦包含启用 swap 情形）；
  - 仅在开启 `systemd=true` 或搭配 Docker Desktop 遇到响应锁死（`WSL#10675`）时，优先保持或切回 `autoMemoryReclaim=dropCache`；紧内存并发编译出现页缓存颠簸时，结合宿主物理内存调整 `memory` 与 `swap` 上限并监测 `/proc/vmstat`；多 Agent 监听大仓时提高 `fs.inotify.max_user_watches=524288`。
- **G-L3-3 多 Agent 并发隔离与安全共享缓存**（`EV-G10`）：同一仓库并发 ≥2 Agent 强制 `git worktree`；可共享 `.git/objects`、`UV_CACHE_DIR`、`sccache`/`ccache`；严禁共享同一 `.venv`、`CARGO_TARGET_DIR` 或跨 OS SQLite WAL；多并发按物理核封顶 `OMP_NUM_THREADS`/`RAYON_NUM_THREADS`。
- **G-L3-4 轻量化观测与 Fail-Closed Hooks / Behavioral Skills**（`EV-G12`、`EV-T10`）：按需复用单机 OTel Collector + 离线解析日志 + Windows ETW / Linux `pidstat`/`strace`；安全红线下沉为确定性 Hooks。

---

## P3 反模式排雷（明确拒绝采用）

| 反模式 | 实证依据与后果 | 证据 ID |
|---|---|---|
| 第三方有损 CLI 输出压缩代理（RTK-ML、Headroom、原版 RTK 等） | PointFive（`arXiv:2607.12161`）实测 `RTK-ML` 净费用反涨 **+6.8%**、`Headroom` 反涨 **+48.4%**，原版 `RTK` 为 **-2.7%** 但置信区间跨零、统计不显著，不作为通用方案推荐 | `EV-T02`（B） |
| 人为大幅压低自动上下文压缩阈值（如 65K–100K 强压） | 任务成功率显著跌 **24.4 pp**，耗时与账单反升 | `EV-T03`（B） |
| 盲目常驻挂载 30+ 工具重型检索/图谱 MCP（如 36 工具 Serena） | 固定吞噬 11.4K+ 首轮前缀，实测工具调用反增 42% | `EV-T08`（B-/C+） |
| 为省额度将子任务/日常问答降级至低等级模型或降低思考强度 | 违反项目核心质量红线（`AGENTS.md §0`、`INDEX.md` `C-09`） | `C-09` |
| 关闭沙箱或开全权限换速度（Turbo、`danger-full-access`、`--dangerously-skip-permissions`、`/disallowAv`、`mitigations=off`） | 暴露于静默删目录（`#185012`）、提示注入接管与安全降级 | `EV-H08`、`EV-G09` |
| 跨 9P 混挂 `\\wsl.localhost` 至 Windows 沙箱或维护脆弱 `subst W:` 劫持脚本 | 引发 90–177s 卡死、沙箱毒化（`#35380`）或 83ms 崩溃（`#9651`） | `EV-G08`、`EV-H04` |
