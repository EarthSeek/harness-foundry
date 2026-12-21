# DeepSeek Harness（DSH）专项优化方案

- **文档状态**：`Stage C 专项安全止血、pwsh/Skills 源码级验证已完成（2026-12-07）；dsh web 交互沙箱按需待测`
- **研究版本基准**：`v0.2.2-rc.5` / `v0.2.3-alpha.4`；**本机实测版本**：CLI 运行时 **`0.2.2-rc.1`**（npm 启动器 `@deepseek-ai/dsh` `0.1.1-rc.2` 指向 `D:\dsh\DSH Desktop` `0.14.0` 内置 `@deepseek-ai/dsh-*` `0.2.2-rc.1`）
- **关联证据**：`EV-H09`、`EV-H10`、`EV-PS02`、`EV-T07`

---

## 1. 架构与执行器摘要

- **定位与成熟度**：MIT 开源 Cordis 插件化微内核底座（`dsh web`、无头 `dsh --profile headless`、Electron Desktop），内置 `Standard`、`PTC`（TypeScript 编排）、`Minimal` 与 `Creator` 预设；**仍处于开发预览期（存在破坏性变更，未经正式安全审计）**。
- **Windows 默认执行器**：`win32` 默认启用一次性 `dsh-tool-pwsh`（带 `-NonInteractive -Command`）并禁用 `dsh-tool-bash`；`minimal` 预设启用持久化 `dsh-tool-pwsh-persistent`。
- **原生 OS 沙箱**：Windows 侧 `dsh-sandbox-windows-acl`（受限令牌 ACL）；Linux/WSL2 侧 `bubblewrap`。

---

## 2. L1 必做与条件化路由方案（结合完整症状判断，不凭单码武断归因）

1. **禁用 `minimal` 预设的持久化 pwsh（`EV-H09`）**
   - 原因：在预览版观测中，持久化 `dsh-tool-pwsh-persistent` 存在沙箱下 `STARTUP_EXITED`（`#15038`）、无沙箱下因缺 `-NonInteractive` 触发 PSReadLine 信任提示挂起（`#14642`，非 PS 7.7 独有，PS 7.4.4 已有同根因 `#24122`）及吞终止异常报错（`#13735`）。日常改用自带 `-NonInteractive` 的 **Standard**（批量任务评估 **PTC**）。
2. **条件化排查 Windows `0xC0000142` 沙箱故障（`EV-H09`）**
   - **明确排除错误做法**：**切勿通过降级 PowerShell**（`#12783`/`#8991` 在 PS 5.1 与 7.6.6 均复现）或**开启 `danger-full-access`** 绕过故障；亦不在 Windows ACL 沙箱下强切 `tool-bash` 或混挂 `\\wsl.localhost`（`#9651`）。
   - **因果边界与排查纪律**：`0xC0000142`（`STATUS_DLL_INIT_FAILED`）是 DLL 初始化失败的结果码，不同宿主/令牌问题可产生同一退出码；`#12783` 列出的是调查与环境假设，单次失败不足以单独确认 GPO/CNG，单次成功也只证明该次调用通过。
   - **有条件路由**：优先使用控制台启动官方 `dsh web`（规避 Electron GUI 子系统无控制台句柄问题 `#10066`/`#12144`），结合本机预览版本、宿主模式（GUI vs 控制台）、预设、沙箱模式与既有错误日志综合判断；若确认在当前 Windows `workspace-write` 下持续无法稳定运行，再将 DSH 迁入本机 WSL2 运行 `dsh web`（继续通过 Windows 浏览器操作，并自动获得 `bubblewrap` + 原生 Bash）。
3. **核查压缩与输出修剪插件未处于禁用态（`EV-H10`）** `[Phase 1.5 授权后以 --dump-config 核查]`
   - 确认 `compaction-basic`、`command-compact`、`tool-result-pruner`（参考默认 `thresholdChars: 8192`、`headChars: 4096`、`tailChars: 1024`）已启用，防范历史禁用缺陷（`#2367`）与长会话二次方膨胀（`#8403`）。
4. **缓解大型 Git 仓库首步阻塞（`EV-H10`）**
   - `dsh-workspace-changes` 在轮次开始时会写临时 Git 索引并生成树对象（`#13245`）。将大体积数据目录纳入 `.gitignore` 并清理缓存；无法改 `.gitignore` 时，记录原配置后在 `cordis.patch.yml` 中将 `@deepseek-ai/dsh-workspace-changes` 的 `timeoutMs` 调低至 `2000`（须写全 5 个配置键：`timeoutMs`、`outputMaxBytes`、`maxFiles`、`maxFileBytes`、`diffTimeoutMs`）。
5. **计费与安全红线（`EV-H10`）**
   - 自 **2026-11-01** 起，DeepSeek 服务端 Search/Fetch API 按 **`$0.75 / 1,000` 次成功请求**计费，纯离线分析可停用搜索插件；
   - 严守官方 `SAFETY.md`：**不安装未经审计的第三方社区插件**（插件权限可直接替换沙箱层），不赋予宿主机敏感凭据写权限。
6. **回退**：停止 `dsh web` 进程、恢复 `cordis.patch.yml` 原文件即可无残留回退。

---

## 3. L2 可选方案

1. **按模型能力与任务形态分流 PTC 与 Standard（`EV-T07`）** `[EXP-04]`
   - 批量多文件提取/跨文件检查在旗舰推理模型下评估 **PTC**（注意 EXP-04 须核对两预设联动变更的插件，无法单变量固定时只对完整预设下结论）；
   - 轻量模型（如 DeepSeek-V4.1-Flash）或单步简单查询保持 **Standard**（`#475`）；
   - 超千事件长会话勿混用 Auto 审核 + PTC（`#12845`），改用 `workspace-write` 分阶段开新会话。
2. **离线批量任务安排于非高峰时段**：使用 `dsh --profile headless` 享受官方非高峰 50% 峰谷单价折扣（核算账单须标明时段单价）。

---

## 4. L3 进阶方案（WSL2 主轨、SSH 插件与离线日志剖析）

1. **WSL2 原生 `dsh web` / `v0.2.3-alpha.4` SSH 远端插件**：重度 Linux 科研与大仓分析直接在 WSL2 ext4 原生运行 `dsh web` + `bubblewrap`（规避 Windows ACL 沙箱问题并保障 `dsh-skill-filesystem` 技能发现）。
2. **离线直读 `session.v4.jsonl.zstd`（`EV-G12`）**：DSH 远端 OTel 仅限反馈触发且历史上曾有超时拖垮连接池问题（`#13333`/`#13605`）；本地观测应离线解析追加写压缩日志。

---

## 5. 已知缺陷与版本状态台账

| Discussion / 来源 | 现象与边界 | 观察版本与基准状态（2026-12） | 本机核查结论 |
|---|---|---|---|
| `deepseek-harness#15038` / `#10066` / `#12144` | Electron GUI 宿主无控制台致沙箱命令失败 | `0.2.2-rc.5` Open | `[控制台 dsh web 规避]` |
| `deepseek-harness#9687` / `#8991` / `#12783` | `workspace-write` 下报 `0xC0000142`（跨 PS 5.1/7.6.6 复现；含环境假设待按日志定位） | Open | `[结合日志条件排查，禁降级 PS]` |
| `deepseek-harness#14642` / `#13735` | 持久化 `pwsh` 缺 `-NonInteractive` 触发 PSReadLine 提示并吞报错 | `0.2.2-rc.5` Open | `[禁用 minimal 预设]` |
| `deepseek-harness#9651` | Windows ACL 沙箱对 `\\wsl.localhost` 崩溃且技能发现失败 | Open | `[禁跨 UNC]` |
| `deepseek-harness#13245` / `#8403` | 轮次开始同步写临时 Git 索引/树对象致大仓首步阻塞；长会话二次方膨胀 | `0.2.2-alpha.3` / `0.2.0-rc.2` Open | `[.gitignore + 查剪枝配置]` |
| `deepseek-harness#475` / `#12845` | 轻量模型 PTC 易错；长会话 Auto+PTC 误拒 `:ptc:1` | Open | `[按模型与任务分流]` |
| `EV-H19`（2026-12-21 实测） | Electron Desktop 内嵌 `.desktop-bin\node.cmd` 通过 `ELECTRON_RUN_AS_NODE=1 "%exe%" %*` 转发，`cmd.exe` 二次解析内联 `node -e` 中的 `\|` / `\|\|` 致 `SyntaxError` | Electron `.cmd` shim 固有解析限制 | `[含管道符的内联脚本改写文件、显式调独立 node.exe 或用 python -c，勿改安装包]` |

---

## 6. 分阶段核查与验证（严格移出有状态操作）

- **Phase 1 被动清点结果（2026-12-07，[`BASELINE_SNAPSHOT.md`](../BASELINE_SNAPSHOT.md)，零服务启动）**：
  - 安装入口：npm CLI **`@deepseek-ai/dsh` `0.1.1-rc.2`**（`%APPDATA%\npm\dsh.cmd`）+ 注册表 `DSH Desktop` **`0.14.0`**（Publisher `DataElement`）。
  - **版本跨度提示**：本机 CLI `0.1.1-rc.2` 显著早于研究基准 `0.2.2-rc.5`（临近历史 `#2367` 压缩/剪枝被禁用版本窗口），Phase 1.5 授权探测时应优先核查 `--dump-config` 及是否需要评估版本对齐；`%USERPROFILE%\.dsh` 目录存在（含 `hooks`/`plugins`/`profiles`/`logs` 等），`sessions` 不存在。`--dump-config` 与 `dsh web` 当前均记 `not_tested`。
- **Phase 1.5 隔离目录配置核查结果（2026-12-07，授权执行，未启动 `dsh web`）**：
  - `dsh --version` 返回 **`0.2.2-rc.1`**（与 Desktop `0.14.0` 资源包内 `@deepseek-ai/dsh-web-app` `0.2.2-rc.1` 对应，纠正了 Phase 1 仅看外层 npm wrapper `0.1.1-rc.2` 的版本号误读）；
  - `dsh --profile web --dump-config` 核实：`Standard` / `PTC` / `Creator` 会话预设内部均已启用 `compaction-basic`、`command-compact`、`tool-result-pruner`（`thresholdChars: 8192`、`headChars: 4096`、`tailChars: 1024`）及一次性 `tool-pwsh`（未命中早期 `#2367` 禁用缺陷）；
  - **两项重要风险提示**：① 顶层 `sandbox-policy` 默认 `mode` 表达式为 `process.env.DSH_PERMISSION_MODE ?? 'danger-full-access'`（命令行/Web 启动时务必显式设 `DSH_PERMISSION_MODE=workspace-write` 或在界面切换，防默认全权限）；② `@deepseek-ai/dsh-workspace-changes` 默认启用且未降超时（大仓仍须用 `.gitignore` 排大目录），且 `0.2.2-rc.1` 正是 `#12845`（长会话 Auto+PTC 误拒 `:ptc:1`）对应版本；
  - `dsh web` 隔离目录单命令测试暂留 `not_tested`（待需要验证 `0xC0000142` 时再单独执行）。
- **Stage C 专项加固与源码级验证（2026-12-07）**：
  - **安全缺口闭环（P2-15）**：原 User 级 `DSH_PERMISSION_MODE` 为 `<unset>`，经 `dsh --profile web --dump-config` 证实会导致 `sandbox-policy` 回落 `'danger-full-access'` 且审批策略退化为 `'never'`。已设置 User 级 **`DSH_PERMISSION_MODE=workspace-write`**（可逆：清空该 User 变量即可恢复），将默认沙箱与审批策略拉回安全 `workspace-write` + `'ask'`；用户原有 `~/.dsh/hooks/` 定制钩子与空的 `cordis.patch.yml` 原样保留未动；
  - **`dsh-pwsh-local` 一手实证**：直接调用本地 `@deepseek-ai/dsh-pwsh-local` 模块 `resolvePwshPath()` 实测返回 **`C:\Program Files\PowerShell\7\pwsh.exe`**（精准命中第一优先路径，不再回落 WindowsApps 别名或 PS 5.1）；
  - **跨端 Skills 原生发现验证**：已通过免管理员 NTFS Junction 挂载 `windows-agent-preflight` 与 `wsl2-agent-preflight` 至 `%USERPROFILE%\.agents\skills\`，并验证 Node `fs.readdir/lstat/stat`（同 `dsh-skill-filesystem/lib/index.js` 逻辑）无错穿透联接并正确解析 `SKILL.md`。
- **后续按需验证**：EXP-04（固定旗舰模型 `Standard` vs `PTC` 完整预设配对对照，需真实 API 额度）。
