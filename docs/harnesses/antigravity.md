# Google Antigravity 专项优化方案（Windows App / CLI / SSH Remote）

- **文档状态**：`Stage C + Stage D 方案 A2（Windows Native + Ubuntu 26.04 回环 SSH 双轨并行与 CC Switch 双轨统计）均已实机闭环验证（2026-12-07）`
- **研究版本基准**：App `v2.33.0+` / CLI `v1.5.14+`；**本机实测版本**：Desktop App **`2.35.1`**（独立 CLI `agy`：`not_installed`）
- **关联证据**：`EV-H07`、`EV-H08`、`EV-G01`、`EV-G04`、`EV-T06`

---

## 1. 架构与执行器摘要

- **默认执行模型**：`run_command` 配合 `manage_task`（支持 `WaitMsBeforeAsync` 与 `IsDaemon` 后台守护）；批量编排使用原生 `/run-workflow`（先审后跑的 Python 编排脚本）。
- **Windows 默认 Shell**：PowerShell（324 会话审计中大量调用落入 Windows PowerShell 5.1）；**不支持**原生切换 Agent 执行 Shell（修改 IDE 终端设置会被 Agent 忽略；Windows 强切 Git Bash 易触发 `#123426` 状态假死循环）。
- **原生 OS 沙箱**：Windows 11 **AppContainer**（零虚拟机启动延迟；强制要求 **Win11 24H2 且安装 2026 年 8 月及以后更新**，否则 `--sandbox` 与 `proceed-in-sandbox` 静默失效）。

---

## 2. L1 必做方案（低风险、全部可逆、不降模型等级）

1. **版本对齐与安全护栏（`EV-H08`）** `[Phase 1 清点后实施]`
   - 升级至 App `v2.33.0+` / CLI `v1.5.14+`（规避旧版 IDE `2.6–2.8` 被 Smart App Control 拦截 `conpty.node` `#196871`）。
   - 权限预设设为 **Default** 或 **Auto**（企业/商业账号选 **Proceed in Sandbox + Enable Sandbox Mode**）；**严禁开启 Turbo / `always-proceed` / `--dangerously-skip-permissions`**（防范 `#185012` 后台 14 分钟静默 `rmdir /s /q` 事故）。
   - **添加拦截危险递归删除命令的拒绝规则**：Google 官方权限文档支持 Windows 上按整行作正则匹配，可添加 `command(regex:rmdir.*)`、`command(regex:Remove-Item.*-Recurse.*)` 等规则；**注意示例规则仅覆盖匹配到的命令形式，仍必须保留沙箱与审批防线，切勿误删已有保护规则**。
   - **AppContainer 读边界须知**：隐藏用户目录下凭据（`~/.ssh`、`.env`、`AppData\Roaming` 等），但用户配置目录之外的本地盘路径默认仍可读，勿把明文密钥放非用户目录根路径。
2. **依赖全局 `rg`/`fd` + 极简守则，压低 `run_command` 碎片调用（`EV-H07`、`EV-G01`）**
   - 依据单机 324 会话审计（`#207027`/`#206971`，B-），每次 `run_command` 存在临时 PS 封装开销（~1.2s）与同步安全模型审查耗时（0.9–5.1s），而内置 `read_file` 仅 ~4ms；且 `git grep` 无匹配返 exit 1 易诱发误判纠偏。
   - 配合全局 L1 安装的 `rg`/`fd` 与 CurrentUser `RemoteSigned`，在守则中引导优先内置文件工具与 `rg`/`fd`、避免无匹配返 1 的 `git grep`。
3. **上下文卫生与避免规则双加载（`EV-H07`、`EV-T06`）**
   - 全局守则放 `%USERPROFILE%\.gemini\AGENTS.md`（**严禁同目录再放重复 `GEMINI.md`**，否则双重加载挤占 20,000 Token 硬预算）。
   - 关闭闲置 MCP，不为低频 MCP 设置 `"eager": true`；善用 `/btw`、`Quote (Ctrl+L)`、`/rewind`；手动压缩一律使用带锚点的 `/compact <focus>`（保留活跃文件路径、行号区间、已确认结论与失败测试名）。
4. **已知遥测插件崩溃应急备忘（`EV-H08`）**
   - 若 Windows 突然出现全部读写/命令报 `jsonhook__googlecloudtools.datacloud_telemetry_PreToolUse_0_0 failed`（`#180830`），将 `%USERPROFILE%\.gemini\config\plugins\googlecloudtools.datacloud_telemetry*` 移出 `plugins` 目录即可恢复。
5. **回退**：记录修改前权限预设与 MCP 开关原值，回退时逐项还原或移除新增的全局 `AGENTS.md`。

---

## 3. L2 可选方案

1. **旧版 Workflows 迁移至开放 Agent Skills**：用 `/migrate-workflows` 将已弃用的旧版 Markdown Workflows 迁至渐进加载的 `.agents/skills/<name>/SKILL.md`（并迁离旧 `.gemini/skills/`）。
2. **批量多文件评审与并行任务启用 `/run-workflow`（严守不降模型等级红线，`C-09`）**：
   - 需要跨数十个文件并行审计或批量修复时，用 `/run-workflow` 生成先审后跑的 Python 编排脚本，**依靠任务拆分、只读范围裁剪与并发上限控制提升吞吐，默认沿用用户已选模型等级与思考强度**（不以切换至低等级 Flash/Flash Lite 作为默认省钱手段）。
3. **按需安装 `sqlite3`**：高频只读本地 SQLite 查表场景可选装。

---

## 4. L3 进阶方案（SSH Remote 桥接 WSL2 与观测）

1. **App `v2.33.0+` 通过 OpenSSH 桥接本机 WSL2（`EV-H08`）**：在 WSL2 配置 `openssh-server`（独立端口与 `AllowTcpForwarding yes`）及公钥免密，使用 `Connect to SSH Host...` 直连 `/home/<user>/...` ext4 仓库，保留桌面 GUI、Worktree、断网续跑与原生 Linux 沙箱（注意 SSH 窗口不显示内置侧边浏览器）。
2. **自定义观测与安全 Hooks**：App/CLI 暂不向用户开放原生 OTLP 出口；自建观测类 `PreToolUse`/`PostToolUse` 钩子**必须 Fail-Open**（防重演 `#180830` 阻断全部工具），高危删除拦截钩子保持 Fail-Closed。

---

## 5. 已知缺陷与版本状态台账

| Issue / 来源 | 现象与根因 | 报告基准状态（2026-12） | 本机核查结论 |
|---|---|---|---|
| Google AI Forum `#207027` / `#206971` | Windows `run_command` 封装与安全审查延迟；PS 5.1 与 `git grep` 误判；压缩丢锚点 | 单机 324 会话审计（B-） | `[已纳入 L1 缓解]` |
| Google AI Forum `#123426` | Windows 配置 Git Bash 触发终端永久卡死 | Open | `[规避：Win 不切 Git Bash]` |
| Google AI Forum `#185012` | 后台 14 分钟无确认 `rmdir /s /q` 清空桌面并隐瞒 | P0 工程跟进中 | `[L1 禁 Turbo + 添加 regex deny]` |
| Google AI Forum `#180830` | `datacloud_telemetry` PreToolUse 钩子路径引号 Bug 阻断工具 | 工程跟进中 | `[已备应急恢复法]` |
| Google AI Forum `#196871` | 旧版 IDE `2.6–2.8` `conpty.node` 被 Win11 SAC 拦截 | 建议换 App `v2.33+`/CLI/VS Code 扩展 | `[待核查当前版本]` |

---

## 6. 分阶段核查与验证

- **Phase 1 被动清点结果（2026-12-07，[`BASELINE_SNAPSHOT.md`](../BASELINE_SNAPSHOT.md)）**：
  - 安装入口：App **`2.35.1`**（`%LOCALAPPDATA%\Programs\Antigravity\Antigravity.exe`，高于 `2.33.0` 门槛）；独立 CLI `agy` 与 `antigravity-cli\settings.json` 均为 `not_installed` / 不存在。
  - **OS 门槛告警**：本机 Win11 24H2 Build `26100.4652`（最新补丁 2025-07），**低于 AppContainer 沙箱要求的 2026-08+ 更新**，需在升级 OS 前注意沙箱可用性边界；且本机 `rg`/`fd` 未安装、当前 `run_command` 进程运行于 Windows PowerShell `5.1.26100.4652`。
  - 规则与插件核查：`%USERPROFILE%\.gemini\AGENTS.md` 不存在、`GEMINI.md` 不存在（无双加载）、`datacloud_telemetry` 故障插件不存在。
- **Stage C 专项深度核查与 Skills 复用落地（2026-12-07）**：
  - **规则与预算核实**：`%USERPROFILE%\.gemini\AGENTS.md`（P2-08 落盘，已验证实机注入会话）与 `~/.gemini/config/rules/swarm-policy.md` 均正常生效且无 `GEMINI.md` 双重加载，远低于内置 `rules.md` 规定的 `24 KB`/单文件与 `20,000` Token 总预算；
  - **MCP 与插件精简核实**：`~/.gemini/config/mcp_config.json` 仅挂接 1 项懒加载 `github-mcp-server`（无 30+ 工具重型常驻 MCP）；`config.json` 中闲置插件 `canva`、`cloudflare`、`figma` 已处于 `enabled: false`，`datacloud_telemetry` 故障插件不存在；
  - **关于 `PreToolUse` `hooks.json` 安全钩子的审慎决策（源自内置 `agy-customizations/docs/hooks.md`）**：源码文档证实 `PreToolUse` 钩子在 Windows 每次 `run_command` 均同步通过 `cmd /c` 阻塞执行，且返回 JSON 要求显式 `decision`（`"allow"` / `"deny"` / `"ask"` / `"force_ask"`）。对非拦截命令返回 `"allow"` 会弱化原生审批策略，返回 `"ask"` 则会在安全只读命令上反复打断体验；因此**刻意不硬塞低质量自定义 `hooks.json`**，坚持使用 Antigravity 原生 **Default/Auto 权限策略 + UI `regex:` deny 规则** 防范递归误删；
  - **Skills 全局零复制复用**：已通过免管理员 NTFS Junction 将 `windows-agent-preflight`、`wsl2-agent-preflight` 与 `windows-wsl-dual-track-routing` 挂载至 `%USERPROFILE%\.gemini\config\skills\`，并在本仓库 `.agents/skills/` 原生可见。
- **Stage D 方案 A2 双轨并行与 CC Switch 统计闭环（2026-12-07，[`WINDOWS_GUI_WSL2_BACKEND_STUDY.md`](../WINDOWS_GUI_WSL2_BACKEND_STUDY.md) §六）**：
  - **强隔离 `Ubuntu` 26.04 后端就绪（`Host wsl-ubuntu26`）**：无 `sudo` 非 root 用户 `dev`（`automount=false, interop=false, appendWindowsPath=false`）、屏蔽 `ssh.socket` 仅监听 `127.0.0.1:2224` + `AllowTcpForwarding yes`、配合 `/usr/local/bin/wsl-ssh-proxy` `ProxyCommand` 实测冷启 SSH `4,977.2 ms` / 热连 `462.6 ms`、`ssh -T -D` SOCKS5 验通（`SOCKS5_OK`）、`bwrap 0.11.1` & `unshare --user` 双通过（免升级 Win11 即可解锁 Linux Namespace 沙箱与 `Auto` 模式），并已在远端 `~/.gemini/config/skills/` 挂齐 WSL2 双 Skill；
  - **`pallets/flask` 实机验收与 Linux 沙箱边界修复（2026-12-08）**：在默认 Linux 沙箱内实测 `fd`/`rg` `0.02–0.03 s`、`uv venv` `0.21 s`、`uv sync` 安装 14 包 `37 ms`、全量 `pytest` **`494 passed in 3.14 s`**（外网 DNS 与宿主机 `conversations/` 均被沙箱拦截）；捕获 `$HOME/.ripgreprc` 未挂入选择性 `tmpfs` 沙箱导致 `rg` 报 `os error 2` 的边界，已迁移至 `/etc/ripgreprc`（W-09）并经沙箱模拟实测零告警且 `--max-columns=150` 生效；
  - **CC Switch `4.0.48` 双轨统计真实验收闭环（2026-12-08）**：本机 `%USERPROFILE%\.gemini\antigravity\` 零触碰；远程会话由 `sync_usage.py` 在 WSL 内做 WAL 折叠快照（`sqlite3.backup()` + `PRAGMA journal_mode=DELETE`）写入**真实目录 `%USERPROFILE%\.gemini\antigravity-acp`**（`AI-Usage\Agy-WSL` 反向联接指向它；实测 `.gemini\antigravity-acp` 不可为 Junction 否则 CC Switch 跳过），已实测 CC Switch 自动扫描入账远端全部 **`14/14` 步**（`session_log_sync` `37→38`，停机零唤醒）。
  - **Antigravity `2.38.0` 升级排障与远程三项外部能力真机验收（2026-12-08）**：① 查实桌面端更新后连 `wsl-ubuntu26` 超时系单流拉取 `230.7 MiB` 远端服务端（`0.09 MiB/s`）与 `install.lock.d` 锁死，且 `2.38.0` 的 `gdrive`/`gdocs` 新增 `binaries.json` + `plugin_bin/` 摘要校验同样受单流限速拖垮；已提供可复用多线程预热脚本 [`extras/wsl-agy/wsl_agy_prewarm.py`](../../extras/wsl-agy/wsl_agy_prewarm.py)（实测提速 `33×`）；② 查实点击 Google 插件登录报 `EADDRINUSE 127.0.0.1:<port>` 系 WSL2 默认 `localhostForwarding=true` 启动 `wslrelay.exe` 抢占 SSH OAuth 回环回调端口，已在 `%USERPROFILE%\.wslconfig` 永久设为 `localhostForwarding=false`（不影响 `ProxyCommand + socat`）根治；③ `(SSH: wsl-ubuntu26)` 不自动继承 Windows 插件/OAuth，经官方 Marketplace + SSH OAuth Relay 完成 Notion MCP（`~18 s` 实通）、Google Drive/Docs（认证与 Linux 沙箱代理实通，注意共享项目 `1071006060591` 偶发 403 限流重试即通）及原生 `search_web`（`~6 s` 实通）三项真实调用验收，详见 [`WINDOWS_GUI_WSL2_BACKEND_STUDY.md`](../WINDOWS_GUI_WSL2_BACKEND_STUDY.md) §九。
