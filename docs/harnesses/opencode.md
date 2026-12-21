# OpenCode 专项优化方案（OpenCode Desktop + `opencode-cli`）

- **文档状态**：`Stage E / v2.0.1 OpenCode Desktop 2.5.1 实机配置、Skills 与 CLI 封装验收已完成（2026-12-20）`
- **本机实测版本**：OpenCode Desktop（`OPENCODE_CLIENT=desktop`）内置 CLI **`2.5.1-x64`**（位于 `%APPDATA%\ai.opencode.desktop\cli\2.5.1-x64\opencode-cli.exe`）
- **关联证据**：`EV-H18`、`EV-PS03`、`EV-T11`

---

## 1. 架构与执行器摘要

- **双形态关系**：OpenCode Desktop 将独立版本的 `opencode-cli.exe` 托管于 `%APPDATA%\ai.opencode.desktop\cli\<version>-x64\`；桌面端默认不会把该版本目录写入系统 `PATH`，因此在外部终端或脚本中执行 `where.exe opencode` 默认返回 `NOT_FOUND`。
- **Windows 执行 Shell 与配置**：
  - 全局配置文件：`%USERPROFILE%\.config\opencode\opencode.jsonc`；支持通过 `"shell": "pwsh"`（或显式绝对路径 `"C:\\Program Files\\PowerShell\\7\\pwsh.exe"` 以防被多版本 `pwsh` 劫持）绑定至系统级 PowerShell `7.6.10 LTS MSI`，避免落回 PS 5.1。
  - **控制台编码陷阱（`EV-OC01`，2026-12-21 二进制与受控对照实证）**：
    - OpenCode Desktop 通过 `opencode-pty.exe` 启动 `pwsh.exe` 时**硬编码了 `-NoLogo -NoProfile -NonInteractive -Command`**，并仅注入 POSIX 变量 `LC_ALL=C.UTF-8` / `LC_CTYPE=C.UTF-8`；
    - Windows 上的 .NET / PowerShell 不读取 POSIX `LC_*`，且 `-NoProfile` 使 `$PROFILE` 永不加载；在中文 Windows（OEM 936）下，受控 `CREATE_NO_WINDOW` / `CREATE_NEW_CONSOLE` 实测进一步证实 **`HKCU\Console\CodePage=65001` 同样不被无头管道继承**，`[Console]::OutputEncoding` 仍回落 `gb2312`，导致中文输出乱码并可能诱发 Agent 误判退出码为 `0` 的正常工具（如 `bash`）；
    - **推荐规避（零风险、勿开系统级 UTF-8 Beta）**：输出中文的 PowerShell 命令显式前缀 `[Console]::OutputEncoding=[Text.Encoding]::UTF8;`（必要时同步设 `$OutputEncoding`），脚本任务统一用 `python -B -X utf8`。
- **规则与跨端 Skills 发现**：
  - 规则加载：支持项目根 `AGENTS.md` 与用户全局 `%USERPROFILE%\.claude\CLAUDE.md`（无需新增重复规则文件）。
  - AAIF Agent Skills：原生扫描 `%USERPROFILE%\.agents\skills\`（实机验证经免管理员 NTFS Junction 挂载的 4 项 Skill 全部可见并可自然语言触发）。
- **安全边界与环境变量卫生（实测）**：
  - OpenCode Desktop 子进程在宿主当前用户权限下运行（无 Windows AppContainer / MXC 内核沙箱），详见 [`cross-harness-security-boundaries.md`](../../.agents/skills/windows-agent-toolchain-remediation/references/cross-harness-security-boundaries.md)；
  - 经 `audit.ps1` 实测，本机 OpenCode 子进程未命中常见 `*_TOKEN`/`*_API_KEY`/`*_SECRET` 变量名后缀（`proc_env_has_token_vars=false`），且未注入常见临时 shim 路径（`proc_path_has_harness_shim=false`），适合作为跨 Harness 只读复核与受控本机工程执行器（注：该布尔探测仅检查常见后缀，不等价于全量零泄露证明）。

---

## 2. L1 必做方案（完全可逆）

1. **绑定系统级 PowerShell 7 LTS MSI（`EV-H18`、`EV-PS03`）**
   - 在 `%USERPROFILE%\.config\opencode\opencode.jsonc` 中确认 `"shell": "pwsh"`，确保命中 `C:\Program Files\PowerShell\7\pwsh.exe`（`7.6.10+`）。
   - 验证：`pwsh -NoProfile -Command '$PSVersionTable.PSVersion.ToString()'`。
2. **部署版本自适配 `opencode.cmd` 包装器（解决 CLI 不在 PATH 且免升级断链）**
   - 不应硬编码 `%APPDATA%\ai.opencode.desktop\cli\2.5.1-x64` 到系统 PATH（桌面端每次升级版本号都会变化）；
   - 在已加固只读的 `C:\Tools\bin\opencode.cmd` 放置动态查找脚本（按修改时间 `/o-d` 取最新安装的 `%APPDATA%\ai.opencode.desktop\cli\*\opencode-cli.exe`，规避 `2.10` vs `2.9` 字典序错排问题）并透传参数 `%*`：
     ```cmd
     @echo off
     setlocal enabledelayedexpansion
     set "OC_CLI="
     for /f "delims=" %%D in ('dir /b /ad /o-d "%APPDATA%\ai.opencode.desktop\cli" 2^>nul') do (
       if not defined OC_CLI if exist "%APPDATA%\ai.opencode.desktop\cli\%%D\opencode-cli.exe" (
         set "OC_CLI=%APPDATA%\ai.opencode.desktop\cli\%%D\opencode-cli.exe"
       )
     )
     if not defined OC_CLI (
       echo [opencode.cmd] opencode-cli.exe not found under "%APPDATA%\ai.opencode.desktop\cli" 1>&2
       exit /b 127
     )
     "%OC_CLI%" %*
     ```
   - 验收：`where.exe opencode` 返回 `C:\Tools\bin\opencode.cmd`，`opencode --version` 返回 `2.5.1`（`RC=0`）。
3. **零复制挂载跨端 Agent Skills**
   - 通过免管理员 NTFS Junction 将本仓库 `.agents/skills/*` 挂载至 `%USERPROFILE%\.agents\skills\*`，与 Codex、DSH、Antigravity、WorkBuddy、ZCode 共享单一事实源。
4. **回退**
   - 删除 `C:\Tools\bin\opencode.cmd`（无需改写 PATH）；按备份还原 `%USERPROFILE%\.config\opencode\opencode.jsonc`；用 `rmdir` 卸载对应 NTFS Junction（不删除源目录）。

---

## 3. 安全边界与协同定位

| 维度 | 实测状态（2026-12-20） | 建议分工 |
|---|---|---|
| **Windows 沙箱级别** | 宿主用户级执行（无 AppContainer / MXC 内核沙箱） | 适合受信任代码库开发、跨端只读审计（如独立复核报告）与交互式工程 |
| **子进程密钥/PATH 卫生** | `proc_env_has_token_vars=false`、`proc_path_has_harness_shim=false` | 优于在子进程环境直接暴露平台 Token 的客户端，仍须严守“不打印凭据”红线 |
| **不信任/高危命令执行** | 缺少 OS 内核写边界 | 建议交由 **Codex（Windows `elevated`/MXC 沙箱）** 或 **Antigravity（WSL2 Linux Namespace 沙箱）** 执行 |
| **自动化验证** | 已纳入 `scripts/audit.py`、`scripts/reconcile.py` 与 `spec/desired-state.json` | 每次运行 `reconcile.py --mode verify` 自动核验 CLI 可解析性与 `opencode.jsonc` 配置 |
