# Unified Symptom-First Troubleshooting Hub / 统一故障排查入口

> **怎么用本页**：遇到报错、乱码、沙箱拒绝或性能突降时，直接按**报错关键词 / 症状**查表定位根因、最小修复与可逆回滚，无需通读长教程。
> 想先一键体检？运行 `python -B -X utf8 scripts/hf.py diagnose --lang zh`（严格零写入）。

---

## 1. 按症状速查表（Symptom -> Root Cause -> Fix -> Rollback）

| 报错关键词 / 症状 | 常见范围 | 第一性原理根因 | 最小修复方案 | 回滚方式 | 深入专页 |
|---|---|---|---|---|---|
| `CreateProcessAsUserW failed: 5` 调用 `pwsh` | Codex Windows `elevated` 沙箱 | 每用户 MSIX 版 `pwsh` 位于受限 `WindowsApps`，跨沙箱令牌无权执行 | 安装系统级 **PowerShell 7.6.10 LTS (MSI)**（`C:\Program Files\PowerShell\7\pwsh.exe`），验通后卸载 MSIX | 卸载 MSI 并按需装回 MSIX | [codex.md](harnesses/codex.md) |
| `rg` 在沙箱内报未识别、退回 `git grep` 灌入数百 KB | Codex Windows 沙箱 | 默认 WinGet 将 `rg`/`fd` 装在 `%LOCALAPPDATA%\Microsoft\WinGet\Packages\`，沙箱用户不可读 | **按需启用（非默认步骤）**：仅当 Codex 沙箱读不到工具时，用 `apply.ps1 -Action MachineToolMirror` 镜像至 `C:\Tools\bin` 并 `/inheritance:r` 加固只读 ACL（保留 WinGet 原包） | 运行自动生成的 `rollback-MachineToolMirror-*.ps1` | [codex.md](harnesses/codex.md) |
| `error: fsmonitor_ipc__send_query: unspecified error on '.git/fsmonitor--daemon.ipc'`（退出码仍为 `0`） | Codex Windows 沙箱 + 桌面端已启 `core.fsmonitor=true` | 桌面用户启动的 `git fsmonitor--daemon` 命名管道默认 DACL 仅授权桌面用户，沙箱内 `git` 连接被拒后刷红字并回落全扫 | 在沙箱内单次加 `-c core.fsmonitor=false`，或对 Codex 主力仓设 `git config --local core.fsmonitor false`（保留 `untrackedCache=true` + `fscache=true`） | `git config --local --unset core.fsmonitor` | [codex.md](harnesses/codex.md) |
| `NtCreateDirectoryObject(\BaseNamedObjects\msys-...): 0xC0000022`（退出码 `-1073741502`） | Codex Windows 沙箱内调 Git Bash / MSYS2 | Windows 受限沙箱/AppContainer 按内核安全设计拦截 MSYS2 全局命名空间对象创建 | **切勿放松沙箱！** 沙箱内统一使用 `pwsh`（系统级 MSI）；需要原生 Bash 走 WSL2 `ext4` 轨道 | 无需改动宿主机 | [codex.md](harnesses/codex.md) |
| 中文输出变 `` / `gb2312` 乱码（即使设了 `$PROFILE` 或 `LC_ALL=C.UTF-8`） | OpenCode Desktop（无头 `pwsh -NoProfile` 管道） | OpenCode 硬编码 `-NoProfile` 且只注入 POSIX `LC_ALL=C.UTF-8`；Windows .NET 无控制台子进程回落 `GetOEMCP()` (936)，实测 `$PROFILE` 与 `HKCU\Console\CodePage=65001` **均不生效** | 需要中文 stdout 时前缀 `[Console]::OutputEncoding=[Text.Encoding]::UTF8;` 或改用 `python -B -X utf8`；**勿开**系统级 UTF-8 Beta 防破坏旧 GBK 软件 | 无需改宿主机，零回滚成本 | [opencode.md](harnesses/opencode.md) |
| `node -e "console.log(a\|\|b)"` 或 `1\|2` 报 `SyntaxError` / 管道被截断 | Electron 桌面端内嵌 `.desktop-bin\node.cmd` shim | `.cmd` 包装器通过 `ELECTRON_RUN_AS_NODE=1 "%exe%" %*` 转发，`cmd.exe` 二次解析内联 `\|` / `\|\|` / `&` | 含 `\|`/`\|\|` 的脚本改为写临时文件执行、显式调独立 `node.exe` 或改用 `python -c`（不建议改桌面端安装包防升级覆盖） | 无需改动安装包 | [deepseek-harness.md](harnesses/deepseek-harness.md) |
| `Requested registry access is not allowed` 读 `ExecutionPolicy` | 受限沙箱内 PS 5.1 预检 | 沙箱令牌无权读取部分注册表执行策略键 | 使用 `v2.5+` [preflight.ps1](../.agents/skills/windows-agent-preflight/scripts/preflight.ps1)（显式 `try/catch` 输出 `unavailable_access_denied`） | 只读脚本，无需回滚 | [SKILLS.md](SKILLS.md) |
| `rg` 在 WSL2 沙箱内报 `os error 2` 找不到配置 | Antigravity / Linux `bwrap` 沙箱 | Linux 沙箱对 `$HOME` 做选择性 `tmpfs` 遮蔽，导致 `~/.ripgreprc` 不可见 | 改用全局 `/etc/ripgreprc`（权限 `0644`）并设置 `RIPGREP_CONFIG_PATH=/etc/ripgreprc` | 删除 `/etc/ripgreprc` 并还原环境变量 | [wsl2-foundation/README.md](wsl2-foundation/README.md) |
| `listen EADDRINUSE 127.0.0.1:<port>` 登录回调冲突 | Antigravity Connect over SSH + WSL2 | Windows `wslrelay` 抢占回环 OAuth 回调端口 | 在 `%USERPROFILE%\.wslconfig` 的 `[wsl2]` 分节设 `localhostForwarding=false`（或跑 `reconcile.py --mode apply-user --approve`） | 还原 `.wslconfig` 备份 | [antigravity.md](harnesses/antigravity.md) |
| `\\wsl.localhost\<Distro>` 资源管理器打不开 | 强隔离 WSL2 发行版 | 同时设 `automount.enabled=false` 与 `mountFsTab=false` 导致 Plan9 服务未起 | 仅恢复 `mountFsTab=true` 并保持 `/etc/fstab` 为空（Windows 可读 Linux，Linux 仍不自动挂 Windows 盘） | 还原 `/etc/wsl.conf` 备份并 `wsl --terminate` | [WINDOWS_GUI_WSL2_BACKEND_STUDY.md](WINDOWS_GUI_WSL2_BACKEND_STUDY.md) |
| `uv` 跨卷硬链接告警，或不同 Harness 命中不同版本 `uv` / `py` | 多盘 Windows（`C:` 与 `D:`）或多 Python 安装 | 缓存跨卷退化拷贝；旧 `~/.local/bin/uv.exe` 与 `C:\Tools\bin\uv.exe` 版本分叉；`py` launcher 默认项与 `python` 不一致 | 设同工作盘 `UV_CACHE_DIR`；备份隔离旧 `~/.local/bin/uv*.exe`；用 `%LOCALAPPDATA%\py.ini` 统一 `py` 默认版本（不删旧 `python.exe`） | 还原备份二进制 / 删除 `py.ini` | [windows-global/README.md](windows-global/README.md) |
| `reconcile.py --mode verify` 报非管理员写权或 `WRITE_DAC` 失败 | 新建 `C:\Tools\bin` 或 `D:\Python*` 目录 | 盘根默认继承 `Authenticated Users:(M)/(F)`，或目录所有者为当前非管理员用户（隐含 `WRITE_DAC`） | 先 `icacls /save` 备份，再 `/inheritance:r` 按 `C:\Program Files\` 模板加固并按需 `/setowner "BUILTIN\Administrators"` | 执行 `icacls /restore` 与回滚脚本 | [ADR-008](decisions/ADR-008-declarative-reconciler-and-wsl-architecture.md) |

---

## 2. 排查纪律（防止把正常现象修坏）

1. **先看退出码，再看文本输出**：中文 Windows 管道乱码曾导致 Agent 把退出码 `0` 的 `bash` 误判为损坏（实测 `C:\Windows\System32\bash.exe` 是正常的 WSL 启动器，勿重装 WSL 或盲改 `System32` PATH 顺序）。
2. **用 `--show-origin` 查 Git 配置**：避免把未设置项的空行误读成其他键的值；`core.quotepath=false` 是**正确方向**（禁用中文八进制转义），切勿“修”回 `true`。
3. **沙箱拒绝访问优先判定为边界有效**：不要通过关闭 Defender、切换 `danger-full-access` 或扩大沙箱写权限来消除工具警告。
4. **需要外部求助？** 运行两条严格零写入命令收集脱敏输出后，使用 [GitHub Issue 模板](https://github.com/EarthSeek/harness-foundry/issues/new/choose)：
   ```powershell
   python -B -X utf8 scripts/hf.py diagnose --lang en
   python -B -X utf8 scripts/reconcile.py --mode plan
   ```
