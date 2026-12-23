# 分阶段实施与验证计划（Validation & Execution Plan）

本计划遵循**“能直接复用的绝不重测、能被动清点的绝不盲改、仅对公开无答案且改变团队决策的少数项做最小实验”**原则。证据等级与适用版本窗口以 [`research/EVIDENCE_LEDGER.md`](../research/EVIDENCE_LEDGER.md) 为准，具体操作与回退步骤以 `docs/windows-global/` 及 `docs/harnesses/` 对应文档为准；本文件仅维护实施分桶、脱敏采集契约与实验协议（避免多处重复维护）。

> **阶段边界**：Phase 0 / 0.5 不执行任何宿主机采集或配置写入；**Phase 1 仅允许 Bucket B1（被动清点）**；Bucket B2（有状态主动探测）、Bucket A 落地与 Bucket C 实验均须单独获得用户授权后在对应阶段执行。

---

## Bucket A：可直接采纳或按条件落地（无需重复做 A/B 实验）

> **通用可逆性前提**：所有系统级全局变更（环境变量、`.ripgreprc`、ExecutionPolicy、Git 配置）均可能影响本机现有脚本或非 Agent 调用者。落地前**必须先记录原值及作用域**；回退时按原值还原（仅在先前未设置时才清空、删文件、`--unset` 或改回 `Undefined`）。

### A.1 低耦合通用基建与排雷红线（核对原值后直接采纳）

| 编号 | 事项 | 关联证据 ID | 归属层级 | 落地前提 / 边界说明 |
|---|---|---|---|---|
| **A-01** | 安装 `rg`、`fd` 进 PATH，并按需配置 `%USERPROFILE%\.ripgreprc`（限制单行长度） | `EV-G01`、`EV-G02` | 全局 L1 | 查现有 PATH 与 `RIPGREP_CONFIG_PATH` 原值；确认不影响既有脚本对完整行输出的依赖 |
| **A-02** | 用户级 `PYTHONUTF8=1` 与 `PYTHONIOENCODING=utf-8` | `EV-G03` | 全局 L1 | 查原值；确认本机无强依赖旧 ANSI 代码页的遗留 Python 脚本 |
| **A-03** | `CurrentUser` 作用域 `RemoteSigned`（仅在当前策略拦截 `.ps1` 时） | `EV-G04` | 全局 L1 | 查 `Get-ExecutionPolicy -List` 原值与作用域 |
| **A-04** | Git `core.fsmonitor`、`core.untrackedCache`、`core.fscache` | `EV-G05` | 全局 L1 | 仅查上述三键原值与作用域（禁止跑全量 `--list`） |
| **A-05** | 部署精简用户级全局执行守则并按六端防冲突表放置（不降模型等级与思考强度） | `EV-T05`、`EV-T06` | 全局 L1 | 查现有全局/项目规则文件防覆盖或双重加载 |
| **A-06** | 严守 Prompt Cache 纪律（中途不切模型/热插拔 MCP、失败用 `/rewind` 替代 `/compact`）与子 Agent 并发约束 | `EV-T01`、`EV-T04` | 全局 L1 | 行为规范；具体并发数值属团队选择而非普遍最优常数 |
| **A-07** | **P3 反模式排雷**：拒绝 RTK/Headroom/Caveman（`EV-T02`，B）、拒绝压低自动压缩阈值（`EV-T03`，B）、拒绝常驻 30+ 工具重型 MCP（`EV-T08`，B-/C+）、拒绝关沙箱/Turbo/防毒驱动（`EV-H08`/`EV-G09`，A/C+）、禁止 Windows 沙箱混挂 `\\wsl.localhost`（`EV-G08`，A/B） | `EV-T02`、`EV-T03`、`EV-T08`、`EV-G08`、`EV-G09`、`EV-H08` | P3 排雷 | 仅查本机是否误装或误开 |

### A.2 各 Harness 条件化 L1 止血项（先由 Phase 1/1.5 确认本机版本与症状再落地）

| 编号 | Harness | 事项摘要（细则与回退见各专项文档） | 关联证据 ID | 触发前提 |
|---|---|---|---|---|
| **A-08** | **Claude Code** | 按症状评估 `CLAUDE_CODE_USE_POWERSHELL_TOOL=0`、`~/.bashrc` 4 行守卫与 `idleCompaction: false` | `EV-H01`–`EV-H03` | 先确认本机版本、Git Bash 可用性、工具链依赖及是否复现 `#81519` 快照症状（原测于 `2.1.220`） |
| **A-09** | **Codex** | 按实机配置核查 `allow_login_shell`、`features.prefer_mxc`、新旧权限隔离、`agents.max_concurrent_threads_per_session` 及禁用混挂 UNC | `EV-H04`、`EV-H05` | 查 Win11 Build、CLI/Desktop 渠道与现有配置层；注意关闭 `allow_login_shell` 可能跳过依赖登录 Shell 的工具环境 |
| **A-10** | **Antigravity** | 升级至 `v2.33+`/`v1.5.14+`、保持 Default/Auto 沙箱并**添加拦截危险递归删除命令的 `regex:` 拒绝规则**、用 `/compact <focus>`、Windows 不切 Git Bash | `EV-H07`、`EV-H08` | 查 Win11 24H2（2026-08+）补丁与版本；正则规则仅覆盖匹配命令，须保留沙箱与审批 |
| **A-11** | **DSH** | 禁用 `minimal` 持久化 pwsh、核查剪枝/压缩配置、大仓排数据目录、绝不以“降级 PS”或 `danger-full-access` 绕过 `0xC0000142` | `EV-H09`、`EV-H10` | 结合预览版本、宿主模式、预设、沙箱与已有日志判断，不凭单个退出码武断归因 |
| **A-12** | **ZCode** | 升级至 `v3.18.2+`、开增强 Find/Grep；若相符环境实际触发 Exit 127（`#466` 原测于 Win10 + `3.10.2`）再切 CMD 并重启；500K 窗口与工作区记忆独立按偏好评估 | `EV-H11` | 用户名编码仅作排障线索，不作为 `3.18.2+` 必然失败结论 |
| **A-13** | **WorkBuddy** | 桌面端升级至 `v5.11.4+` 并按需关闭常规智能体团队；CLI 隔离 `CODEBUDDY_CONFIG_DIR`、禁父记忆扫描、保留 Git Bash（注：60/90 天保留期属**不可逆留存策略**，归入 L2 由用户自选） | `EV-H13` | 查双端版本与共存情况 |

> **注（关于原 A-14 WSL2 `.wslconfig` 固定值）**：经独立审查复核（`CH-04 C-07`），微软默认 swap 随宿主内存动态计算，且 `WSL#40420` 包含启用 swap 的情形；固定 `8–16GB swap` 与一刀切禁 `gradual`/零 swap 移出 Bucket A 直接采纳，调整为 **L3 按负载与版本条件评估项**（见 [`docs/windows-global/README.md`](./windows-global/README.md)）。

---

## Bucket B：分两层的本机体检（严格分离“被动清点”与“有状态主动探测”）

### Bucket B1：Phase 1 纯被动清点（零写入、零 Profile 执行、零会话启动、源头防凭证泄露）

**硬性安全边界**：
1. **绝不执行有状态动作**：不加载用户 PowerShell Profile（不跑带 Profile 的启动计时）、不启动 `dsh web` 或任何本地服务、不发起新模型/工具会话、不执行会写日志或索引的主动沙箱探测命令、不运行 `/context` 或 `/sandbox` 交互会话。
2. **绝不全量 dump 敏感配置**：禁止执行 `git config --global --list`、禁止打印代理环境变量原始值、禁止通配枚举 `CODEBUDDY_*` / `ANTHROPIC_*` / `OPENAI_*`、禁止打印整份 `config.toml` / `settings.json` / MCP 含密钥段或 `.sandbox-secrets/`。
3. **统一字段白名单与缺失状态枚举**：
   - 允许的标准状态值：`installed` / `not_installed`（未安装） / `unreadable`（无权限或不可读） / `not_tested`（本阶段未执行主动测试） / `unknown`（元数据不足无法判定）。
   - 所有路径输出必须将真实用户目录替换为 `%USERPROFILE%`、`%LOCALAPPDATA%` 等占位符；任何凭证/口令/Token 必须在采集命令层即过滤，**不得进入终端输出、会话上下文或日志**。

| 采集域 | 仅允许读取的白名单字段 | 禁止读取/输出内容 | 输出格式约定 |
|---|---|---|---|
| **OS 基线** | Windows 11 Build / UBR、已安装最新累计更新月份 | 机器序列号、域/账号名、SID | `os_build`, `cu_month` |
| **PowerShell 静态清点** | `Get-Command pwsh, powershell -All` 候选路径列表；当前进程 `$PSVersionTable`（**明确标明仅代表当前进程，不外推至全部候选与六端**）；包注册/安装元数据（如 Appx/MSI 注册项）辅助判断安装形态；`$PROFILE` 各路径的 `Test-Path` 存在性（必要时仅静态只读检查加载语句，不执行） | 执行用户 Profile 脚本、凭当前进程版本推断其他二进制版本 | 每候选二进制单列：`path_placeholder \| pkg_form(msi/msix/zip/unknown) \| version_source`；`profile_exists(bool)` |
| **ExecutionPolicy** | `Get-ExecutionPolicy -List`（Scope + Policy 两列） | 无 | 表列原值 |
| **PATH / 用户名 / 基础 CLI** | `where.exe bash` 首项及顺序（占位符化）；`$env:USERPROFILE` 仅输出 `ascii_only: true/false`；`Get-Command rg, fd, uv, git` 路径与静态 `--version` | 完整原始用户名字符串、完整 PATH 中无关私有路径 | 布尔值 + 占位路径 + 版本号 |
| **Git 缓存三键** | 仅查 `core.fsmonitor`、`core.untrackedCache`、`core.fscache`（带 `--show-origin` 作用域，源路径占位符化） | `git config --global --list`、remote URL、`http.extraheader`、credential helper | 三键各自的 `value \| scope` 或 `unset` |
| **环境变量白名单** | 仅显式检查：`PYTHONUTF8`、`PYTHONIOENCODING`、`RIPGREP_CONFIG_PATH`（仅存在性/占位路径）；`HTTP_PROXY`/`HTTPS_PROXY`/`ALL_PROXY`/`NO_PROXY` **仅输出 `set`/`unset`**；`CLAUDE_CODE_USE_POWERSHELL_TOOL`、`CODEBUDDY_USE_POWERSHELL_TOOL`、`CODEBUDDY_DISABLE_PARENT_MEMORY`、`CODEBUDDY_BASH_ASSISTANT_BUDGET_MS`、`CODEBUDDY_CONFIG_DIR`（仅记是否与桌面端目录分离） | 代理 URL 原始值、任意通配符（如 `CODEBUDDY_*`、`*TOKEN*`、`*KEY*`、`*SECRET*`） | 白名单键状态表 |
| **CC Switch（若已装）** | 文件存在性；静态解析 `settings.json` 仅提取 `sessionAutoSyncEnabled`（布尔）与 `claudeConfigDir` 是否包含 `\\wsl.localhost`（布尔） | API key、OAuth token、供应商 URL/账号 | `installed/not_installed` + 两项布尔值 |
| **WSL2 静态元数据** | 仅读取现有 WSL 安装/包元数据（`wsl.exe` 存在性及包版本元数据）与发行版注册元数据（如 `HKCU\Software\Microsoft\Windows\CurrentVersion\Lxss` 下的发行版名与版本整数）；`%USERPROFILE%\.wslconfig` 是否存在及白名单键（`memory`/`swap`/`networkingMode`/`autoMemoryReclaim`）；**WSL 运行态一律记 `not_tested`** | 执行 `wsl --status`、`wsl -l -v`（经 `SvcComm` 本地 COM 可能激活已停止的 `WslService`）、私有挂载路径与凭据 | 静态元数据与配置白名单表（运行态固定标 `not_tested`） |
| **Harness 元数据与配置白名单（历史 Phase 1 六款基线；现已扩展至七款含 OpenCode）** | 静态二进制/包元数据版本号（或 `not_installed`）；白名单配置键存在性与非敏感取值（如 Codex `allow_login_shell`/`prefer_mxc`/`windows.sandbox`/`default_permissions`/`max_concurrent_threads_per_session`；Claude `~/.bashrc` 是否含清理守卫与 `idleCompaction`；Antigravity `~/.gemini/` 是否同时存在 `AGENTS.md` 与 `GEMINI.md` 及 `datacloud_telemetry` 插件存在性；DSH 既有配置与既有日志摘要；OpenCode `opencode.jsonc`；ZCode `vcruntime140.dll` 存在性与设置页状态；WorkBuddy 双端版本与目录隔离状态） | MCP 环境变量/headers/Token、认证文件、`.sandbox-secrets/`、完整用户 Prompt 或对话日志 | 按四列标准落盘：`入口 \| 版本来源 \| 结果 \| 证据范围` |

**落盘与脱敏边界（`S-02`）**：
- **本地临时原始输出**：仅写入已被 `.gitignore` 忽略的 `local-snapshots/`（严禁纳入版本控制或共享）；
- **可入库脱敏摘要**：仅包含经白名单过滤和占位符替换后的结构化表格，回填至各 `docs/harnesses/*.md` 的“本机实测版本 / 核查结论”及一份脱敏基线汇总，每条显式标注 `入口 | 版本来源 | 结果 | 证据范围`；
- **Phase 1 合法退出条件（历史 Phase 1 覆盖六款；当前仓库统一索引已扩展至七款含 OpenCode，见 [`harnesses-matrix.json`](../data/compatibility/harnesses-matrix.json)）**：各 Harness 均已有明确记录，其中 `not_installed`、`unreadable`、`not_tested`、`unknown` 均为合法终态，**不要求为补齐版本而临时安装或启动任何未用工具**。

### Bucket B2：授权后的主动低风险探测（Phase 1.5 — 有状态验证，现阶段均记 `not_tested`）

以下操作会执行用户脚本、启动子进程/本地服务、或写入沙箱日志/临时状态，**严禁混入 Phase 1 被动清点**，需在 Phase 1 完成后由用户单独授权执行：
1. **PowerShell Profile 加载耗时对比**：对比默认启动与 `pwsh -NoLogo -NoProfile -NonInteractive` 的冷启耗时（因加载 `$PROFILE` 会执行用户脚本）。
2. **Codex MXC 沙箱探测（适用于 CLI `0.162.0+`）**：按官方示例分两条独立语句执行，防止 PowerShell 在调用外部程序前提前展开 `$LASTEXITCODE` 导致误报：
   ```powershell
   codex -c windows.sandbox=mxc sandbox --include-managed-config --permission-profile :workspace -- cmd.exe /d /c echo MXC_OK
   $LASTEXITCODE
   ```
   > 仅能证明该配置下经 `cmd.exe` 的单次启动成功，**不能验证 `pwsh` alias**，且可能生成 `.sandbox/sandbox.log`。
3. **DSH 配置导出与受控目录 `dsh web` 探测**：运行 `dsh --profile web --dump-config`；在专用隔离测试目录（非活跃业务 Git 仓，防 `dsh-workspace-changes` 写入临时索引对象）下测试控制台 `dsh web` 单条命令并记录完整预览版本、宿主模式、预设、沙箱与退出码。
4. **需打开交互会话的内置命令检查**：如 Antigravity `/context`、Claude Code `/usage` & `/sandbox`、WorkBuddy `/context all`。
5. **WSL 运行态与发行版实时状态查询（按需）**：若确需核对当前 WSL 运行状态与默认配置摘要，再单独授权运行 `wsl --status` 与 `wsl -l -v`（二者会经 `SvcComm` 本地 COM 连接服务，服务原先停止时可能被激活）。

---

## Bucket C：需要真正补充的最小对照实验（Phase 3，按需触发）

仅当**“公开资料无定论，且结果会实质改变团队 L1/L2 推荐”**时才触发。方法学复用 [`LittleMeHere/agent-shell-context-bench`](https://github.com/LittleMeHere/agent-shell-context-bench)，不自建重型 Benchmark 平台。

### 统一实验控制与真实账单核算协议

1. **变量锁定与防顺序偏差**：同一模型版本、同一思考强度（**严禁降级模型或思考强度**）、同一权限与沙箱模式、同一初始 Git Commit（用 `git worktree` 切独立工作区）；因跨应用新会话不能保证上游前缀缓存已冷，配对试验**必须交替 A/B 执行顺序（AB / BA）**，并记录实际观测到的缓存命中率与轮次波动。
2. **四项统一指标与质量否决**：
   - **任务完成质量**（自动化测试通过率或固定核对清单评分；**质量退化一票否决**；若样本量或波动不足以区分差异，必须诚实记录 **`证据不足（Inconclusive）`**，严禁凭 2–3 个小样本草率升格为团队默认）；
   - **端到端耗时（秒）与总 API 轮次**；
   - **真实计费口径账单（按供应商字段精确映射）**：
     - **OpenAI Responses API**：`input_tokens` **包含**缓存部分；计算普通未缓存输入费时须扣除缓存读取（及对应缓存写入，若模型单列）后再乘单价；
     - **Anthropic Messages API**：`input_tokens` **已排除** `cache_creation_input_tokens` 与 `cache_read_input_tokens`，三者各自乘对应单价求和；
     - 按实际提供商、模型版本、缓存 TTL、计费日期（含峰谷时段）及服务端工具调用费（如 DSH Search/Fetch `$0.75/1K`）分别核算；**明确区分“订阅额度消耗”、“按公开单价估算”与“可核对真实账单”**——仅具备估算数据时，采纳门槛亦标为“估算降幅”。
   - **命令失败/重试次数与人工干预次数**。

### 精简实验清单（最多 5 项，按需触发）

| 实验 ID | 验证目标 | 触发条件 | 严格隔离的对照设计（A vs B） | 判定门槛与范围限定 |
|---|---|---|---|---|
| **EXP-01** | **PowerShell 7.6.10 vs 7.7.0 发行运行时与安装形态兼容/性能**（[`powershell-7.6-vs-7.7.md`](../research/topics/powershell-7.6-vs-7.7.md)） | Phase 1/1.5 发现本机命中 `pwsh` 沙箱/alias 故障，或需确定团队正式推荐时。 | **严禁混测，拆分为两组**：<br>① **发行运行时组合组**：同架构 `7.6.10` vs `7.7.0` **self-contained ZIP** 绝对路径 + 同参数（`-NoLogo -NoProfile -NonInteractive`）+ 同 Harness 与沙箱（注明 `.NET 10` vs `.NET 11` 随版本同步变动，测得的是两个发行运行时组合）；<br>② **安装封装组**：在同一 `7.6.x` 补丁内比 **MSI / MSIX（分列 WindowsApps alias 与包内绝对路径）/ ZIP**；在同一 `7.7.x` 补丁内比 **MSIX（alias vs 包内路径）/ ZIP**（`7.7` MSI 标为 `不提供`）。 | 输出兼容性矩阵（通过/失败/延迟差），不预设结论；结论严格绑定测试的版本与封装形态。 |
| **EXP-02** | **Codex `tool_output_token_limit` 拐点**（`EV-T09` · [`ADR-010`](./decisions/ADR-010-exp02-codex-tool-output-token-limit.md)） | 高频遇到长报错日志刷屏且考虑覆写默认值时；本机若**主力模型更换**或**长日志任务明显增多**则重跑第一步离线回放。 | **两步门控（不改 `~/.codex/config.toml`、不降模型/思考强度）**：<br>① **第一步离线回放（零 API 调用）**：运行 [`bench/replay_codex_tool_limit.py`](../bench/replay_codex_tool_limit.py) 同时扫描 `~/.codex/sessions` 与 `~/.codex/archived_sessions`（含 `.jsonl` 与 `.jsonl.zst`、同会话去重、解码失败显式报数），按 Codex `0.174.0` 真实顺序锚定 `pos = 紧随 token_count.input_tokens`，后续请求按 `cached_input_tokens > pos` 计缓存读、否则计新输入/缓存写，遇压缩清空，并同时输出 `4 B/tok` 与 `3 B/tok` 敏感性及 CC Switch 覆盖率；<br>② **第二步真机配对（获批后执行）**：扩展 `bench/run_codex_ab_bench.py`，单变量传 `-c tool_output_token_limit=2000`，3 类长输出任务（A 报错在末尾 / B 报错在中间 / C 读多份长源码）各 4 对共 24 轮交替执行，累计折算 `$15` 止损，保留全部失败与超时轮次。 | **第一步门控与重跑条件**：`4 B/tok` 与 `3 B/tok` 均 `<10%` 则止损保持默认；任一 `>=10%` 先停下报告、由负责人结合近期体量决策；主力模型更换或长日志任务明显增多时重跑离线回放，**近 30 天上限达 `10%` 再考虑付费对比**。<br>**第二步结论规则**：通过＝处理组成功数 ≥ 默认组、各任务重查中位数增加 ≤1、配对费用中位数降 ≥10% 且 95% 区间不跨 0；处理组成功数更低＝不采用 `2000`（可另提 `4000`）；其余＝记`证据不足`。<br>**2026-12-22 本机实测与决策**：全部历史（564 文件 / 557 独立会话，`2026-06-09..12-21`，`$729.26`）`2000` 上限 **`14.66%`**（`$106.91`，4 B/tok）/ **`19.55%`**（`$142.55`，3 B/tok），达到门槛；但 `2026-12-07` 之后仅 **`3.97%`**（约 `$9/月`，同期主力模型换为 `gpt-6.3-astra` 占之后费用 `91%`，差距不能归因于 `.ripgreprc`/`rg`/`fd`），低于试验价值 → **不启动第二步，保持默认（不推广为“2000 对所有人都不值得”）**。 |
| **EXP-03** | **WorkBuddy CLI 只留 Git Bash vs 双 Shell 并存**（`EV-H14`） | 本机高频使用 WorkBuddy Code CLI 时。 | **严格单变量**：仅切换 `CODEBUDDY_USE_POWERSHELL_TOOL`（默认开启 vs `0`），保持 Git Bash 路径及其他配置完全一致（若另需测试锁定 `CODEBUDDY_POWERSHELL_PATH`，单独另做一对实验）。 | B 组命令报错重试下降且不阻碍常用 Windows 命令时固化至 CLI L2；否则保持默认或记 `证据不足`。 |
| **EXP-04** | **旗舰模型原生 PTC / Code Mode / REPL 批处理实效**（`EV-T07`） | 计划将 15+ 文件批量提取/核对沉淀为团队 L2 模式时。 | 在每款 Harness 内**分别**配对（如 DSH `Standard` vs `PTC`、WorkBuddy `cli` vs `ptc`）；先查明两预设除编排外还联动改变了哪些工具/插件——若无法固定单变量，结论明确限定为**完整预设对比**；按固定核对清单逐项检查提取结果与遗漏。 | 核对清单零关键遗漏，且轮次降 ≥25% 或（估算/实测）账单降 ≥15% 时固化为同类批处理 L2（单步任务禁用）。 |
| **EXP-05** | **按需选做：原生 LSP / ReFS Dev Drive / WSL2 GPU 组合选型**（`EV-T08`、`EV-G09`） | 仅在进入 L2/L3 优化大型科研仓、Windows 小文件构建或紧显存（>80% VRAM）GPU 任务时按需触发对应子项。 | **各自独立配对，不混为一谈**：<br>① **LSP 子项**：同一环境内纯 Grep+Read vs 官方原生 LSP（如 `pyright-lsp`）；<br>② **Dev Drive 子项**：同一 Windows 宿主上 NTFS vs ReFS Dev Drive 运行同一 I/O 构建任务；<br>③ **部署组合子项（仅紧显存 GPU 触发）**：Windows 原生 vs WSL2 ext4 整体部署组合对比（因 OS/文件系统/驱动/GPU-PV 同时变化，结论仅用于部署组合路由，不归因单一变量）。 | 分别满足质量不降与对应收益阈值（LSP 编译重试降 ≥25%；Dev Drive 实测显著缩时；WSL2 GPU 遇 OOM 或慢 >15% 则高显存训练留 Windows）。 |
