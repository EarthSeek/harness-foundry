# Stage B：WSL2 公共基础环境优化与 Windows / Linux 实证对照

- **完成日期**：2026-12-07
- **实测宿主环境（已脱敏）**：Windows 11 24H2 Build `26100.4652`、宿主物理内存 **`15.8 GB`**、32 逻辑核、WSL Appx `3.0.5.0`、内核 **`6.18.58.1-microsoft-standard-WSL2`**、`.wslconfig`（`memory=8GB`, `swap=32GB`）。
- **关联证据**：`EV-G08`、`EV-G10`、`EV-G11`、[`PHASE3A_EMPIRICAL_REPORT.md`](../PHASE3A_EMPIRICAL_REPORT.md)；原始实测 JSON 存于 `.gitignore` 忽略的 `local-snapshots/2026-12-07_phase4-wsl2-vs-windows-bench.json`。

---

## 一、本机 3 套 WSL2 发行版角色诊断（先诊断再动手，不破坏既有隔离）

| 发行版 | OS 版本 | 默认用户 | `/etc/wsl.conf` 隔离特征 | 本机角色定位与处理策略 |
|---|---|---|---|---|
| **`Ubuntu-24.04`** | Ubuntu 24.04 LTS | `earthseek` | `systemd=true`、`automount=false`、`interop=false`、`appendWindowsPath=false`（**0 条 Windows PATH 污染**） | **主隔离研发轨**（含 `/home/earthseek/projects/`、原生 `bwrap 0.9.0` + `socat 1.8`）：保留现有隔离配置不动，补齐现代 CLI 与 Git/inotify 公共底座 |
| **`* Ubuntu`**（默认） | Ubuntu 26.04 | `dev`（UID `1000`） | `systemd=true`、`default=dev`、`automount=false`、`mountFsTab=false`、`interop=false`、`appendWindowsPath=false`（W-05/W-07 强隔离加固，`0` 条 `/mnt/` 污染） | **Antigravity SSH 强隔离执行轨（方案 A2）**：补齐全部现代 CLI、`uv 0.13.13`、`bwrap 0.11.1` 与仅回环 `127.0.0.1:2224` `sshd` + 按需冷启 `ProxyCommand`，免升级 Win11 解锁 Linux Namespace 沙箱 |
| **`Ubuntu-ZCode`** | Ubuntu 24.04 LTS | `glm` | `systemd=true`、`automount=false`、`interop=false`、`appendWindowsPath=false`（**保持原样未改**） | **ZCode 专用托管发行版（方案 B）**：零改动 `/etc/wsl.conf` 与 `/home/glm/.zcode/`，仅增补 `rg`/`fd`/`jq`/`sqlite3`/`.ripgreprc`/Git 底座（W-08），保留既有 `AI-Usage\ZCode-WSL` CC Switch 闭环 |

### `.wslconfig` 客观评估（遵守 `EV-G11` 不盲改）
- 宿主总物理内存为 **`15.8 GB`**，现有 `memory=8GB`（50% 配额）与 `swap=32GB` 合理且稳健，**维持不变**；
- 三套发行版均启用 `systemd=true`，按 `EV-G11` / `WSL#10675` **刻意不开启 `autoMemoryReclaim=gradual`**（防止响应锁死）；
- WSL2 内核 `6.18.58.1` 默认已提供 `fs.inotify.max_user_watches = 524288`，仅 `max_user_instances` 默认 `128` 偏低，已在两套发行版按需提至 `512`。
- **附带排查发现（未擅动）**：`Ubuntu-24.04` 的 `/etc/apt/sources.list.d/` 中 Claude Code apt 源存在两行 `deb` 缺少换行拼接成 `maindeb` 的格式告警；遵照用户禁动 Claude Code 约束保持原样未改，后续若需在 Linux 更新 `claude` 可手动补回换行符。

---

## 二、本机已落地的 WSL2 公共底座优化与精确回退（零 API 消耗、全部可逆）

| 编号 | 落地项 | 作用发行版 | 验证输出 | 精确回退方式 |
|---|---|---|---|---|
| **W-01** | 安装 **`ripgrep` (`rg`)、 `fd-find` (`fd`)、`jq`、`sqlite3`**（`Ubuntu` 26.04 补齐 **`socat`**）并建 `/usr/local/bin/fd -> /usr/bin/fdfind` | `Ubuntu-24.04` & `Ubuntu` (26.04) | `Ubuntu-24.04`：`rg 14.1.0`、`fd 9.0.0`、`jq 1.7`、`sqlite3 3.45.1`、`bwrap 0.9.0`（`BWRAP_SMOKE=OK`）、`socat 1.8.0.0`；<br>`Ubuntu` 26.04：`rg 15.1.0`、`fd 10.3.0`、`jq 1.8.1`、`sqlite3 3.46.1`、`bwrap 0.11.1`（`BWRAP_SMOKE=OK`）、`socat 1.8.1.1` | `rm -f /usr/local/bin/fd` 并按需 `apt-get remove ripgrep fd-find jq sqlite3` |
| **W-02** | 配置 `~/.ripgreprc`（`--max-columns=150` / `--max-columns-preview` / `--smart-case`）与 `/etc/profile.d/earthseek-agent-env.sh`（导出 `RIPGREP_CONFIG_PATH`、`PYTHONUTF8=1`） | `Ubuntu-24.04` (`earthseek`) & `Ubuntu` (`root`) | 登录/交互会话验证 `RIPGREP_CONFIG_PATH` 生效；修改前已备份 `.bashrc.pre-agent-opt.bak` | 删除 `.ripgreprc`、`/etc/profile.d/earthseek-agent-env.sh`，用 `.bashrc.pre-agent-opt.bak` 还原 `.bashrc` |
| **W-03** | 启用 Git **`core.untrackedCache=true`** 与 **`core.quotepath=false`**（原值均为 `unset`） | `Ubuntu-24.04` (`earthseek`) & `Ubuntu` (`root`) | 两端均验证返回 `true` / `false`（消除中文路径八进制转义） | `git config --global --unset core.untrackedCache` 与 `--unset core.quotepath` |
| **W-04** | 新增 `/etc/sysctl.d/99-agent-inotify.conf` 提升 `fs.inotify.max_user_instances = 512`（保持 `watches = 524288`） | `Ubuntu-24.04` & `Ubuntu` (26.04) | `sysctl -p` 生效，实测 `instances=512`、`watches=524288` | 删除 `/etc/sysctl.d/99-agent-inotify.conf` 并恢复默认 `128` |
| **W-05** | 在 `/etc/wsl.conf` 追加 `[interop]` + `appendWindowsPath=false` 并重载发行版（保留默认 `automount`） | `Ubuntu` (26.04) | `wsl2-preflight.sh` 验证：`PATH_MNT_WIN_ENTRIES` 由 **`35 → 0`**（总条目 `44 → 9`），`npm`/`claude`/`dsh` 跨 OS 串扰归零；缺失命令 20 轮中位耗时由 **`247.84 ms → 6.67 ms`（快 `37.2×`）** | 用 `/etc/wsl.conf.pre-agent-opt.bak` 覆盖还原 `/etc/wsl.conf` 并执行 `wsl --terminate Ubuntu` |
| **W-06** | 安装官方 Linux 版 **`uv 0.13.13`**（单包 SHA-256 `F5721CCF97321AF0B405CA7D615A830A332848E3DFB293BCD93E95C829AB37A9` 校验，免重复下载）并挂载 `~/.agents/skills/wsl2-agent-preflight` | `Ubuntu-24.04` (`earthseek`) & `Ubuntu` (26.04) | 两盘登录态与非登录 `bash -c` 均验证 `uv 0.13.13` 可用，且在无 `pip`/`ensurepip` 的 `Ubuntu-24.04` 上成功创建隔离虚拟环境（`Python 3.12.3 prefix_ok: True`；`Ubuntu 26.04` `Python 3.14.4 prefix_ok: True`）；`~/.agents/skills` 就绪 | 删除 `~/.local/bin/{uv,uvx}`、`/usr/local/bin/{uv,uvx}` 与 `~/.agents/skills/wsl2-agent-preflight` |
| **W-07** | **方案 A2 强隔离与 Antigravity 回环 SSHD**：建无 `sudo` 普通用户 `dev`（UID `1000`）、配置 A1 级 `/etc/wsl.conf`（`automount=false, interop=false, appendWindowsPath=false`）、装 `openssh-server 1:10.2p1` 仅绑 `127.0.0.1:2224` + `AllowTcpForwarding yes`、禁用并 `mask` `ssh.socket`、部署 `/usr/local/bin/wsl-ssh-proxy` 并配 `dev` 的 CLI/Skills（含 `~/.gemini/config/skills` 软链） | `Ubuntu` (26.04) | `ss -tln` 仅监听 `127.0.0.1:2224`；冷启 SSH **`4,977.2 ms`**、热连 **`462.6 ms`**；`ssh -L` 与 Antigravity 实机命令 `ssh -T -D` SOCKS5 均通过（`SOCKS5_OK`）；`dev` 非 root `bwrap` 与 `unshare --user` 双通过 | 停止并卸载 `openssh-server`、删 `/usr/local/bin/wsl-ssh-proxy`、用 `/etc/wsl.conf.pre-a2.bak` 还原 `/etc/wsl.conf` 并 `wsl --terminate Ubuntu` |
| **W-08** | **方案 B 只增不改 CLI 底座**：安装 `ripgrep 14.1.0`、`fd-find 9.0.0`（+ `/usr/local/bin/fd`）、`jq 1.7`、`sqlite3 3.45.1`，为 `glm` 补齐 `.ripgreprc`、`/etc/profile.d/earthseek-agent-env.sh` 与 Git `untrackedCache`/`quotepath`（零改动 `/etc/wsl.conf` 与 `.zcode/`） | `Ubuntu-ZCode` (`glm`) | 4 工具全通过验证；`/etc/wsl.conf` 逐字节未改；`/home/glm/.zcode/cli/db/db.sqlite` 只读核验 `model_usage = 2,483` 行完好（既有 CC Switch 统计零影响） | 删 `/usr/local/bin/fd`、`.ripgreprc` 与 `/etc/profile.d/earthseek-agent-env.sh`，用 `.bashrc.pre-agent-opt.bak` 还原并按需卸载新增 `apt` 包 |
| **W-09** | **Antigravity Linux 沙箱 `ripgrep` 配置迁移**：新增 `/etc/ripgreprc`（`0644`，`--max-columns=150`/`--max-columns-preview`/`--smart-case`），并将 `/etc/profile.d/earthseek-agent-env.sh` 与 `/home/dev/.bashrc` 中 `RIPGREP_CONFIG_PATH` 由 `$HOME/.ripgreprc` 切换至 `/etc/ripgreprc` | `Ubuntu` (26.04) | 模拟 Antigravity 选择性 `--tmpfs /home/dev` 沙箱实测裸跑 `rg`：`RC=0`、`SANDBOX_RG_ERR=False`、`SANDBOX_MAX_COLUMNS_ACTIVE=True`（413 字符行截断至 `181` 字符），彻底消除 `os error 2` 告警 | 删除 `/etc/ripgreprc` 并将两处 `RIPGREP_CONFIG_PATH` 改回 `$HOME/.ripgreprc` |

---

## 三、本机同语料硬核实证：Windows NTFS vs WSL2 `ext4` vs `/mnt/d` 9P（2026-12-07）

在**同一台物理工作站**上，使用**完全相同的 4,050 个真实文件语料**（`D:\Git\usr\share`，经单流 `tar` 管道同步至 WSL2 `ext4` 临时目录，耗时 `21.7 s`；对比直接在 9P 执行 `cp -a` 逾 3 分钟仍未完成），执行同参数对照测量：

| 测量维度 | **WSL2 原生 `ext4`** | **Windows 原生 NTFS** | **WSL2 跨 9P（`/mnt/d`）** | 实证倍率与核心结论 |
|---|---:|---:|---:|---|
| **文件发现**（`fd --type f`，4,050 文件） | **`16.63 ms`**（5 轮中位） | **`119.83 ms`**（5 轮中位） | **`698.98 ms`**（3 轮中位） | **`ext4` 比 Win NTFS 快 `7.2×`，比 `/mnt/d` 9P 快 `42.0×`**（Win NTFS 亦比 9P 快 `5.8×`） |
| **全文检索**（`rg --no-config -li copyright`，683 命中） | **`46.45 ms`**（5 轮中位） | **`479.28 ms`**（5 轮中位） | **`4,921.17 ms`**（3 轮中位） | **`ext4` 比 Win NTFS 快 `10.3×`，比 `/mnt/d` 9P 快 `106.0×`**（Win NTFS 亦比 9P 快 `10.3×`） |
| **非交互 Shell 派生**（`echo OK`） | **`5.02 ms`**（Linux `/bin/bash -c`，20 轮中位） | `185.9 ms`（Git Bash `-c`）<br>`1,240.0 ms`（`pwsh 7.6.10` MSI） | — | **WSL2 `/bin/bash -c` 比 Win Git Bash 快 `37×`，比 Win `pwsh 7.6.10` 快 `247×`** |
| **OS 进程沙箱开销** | **`16.93 ms`**（`bwrap --ro-bind / / ... /bin/bash -c`，20 轮中位） | `6,547–8,729 ms`（Codex CLI `elevated` 单次冷调） | — | **`bubblewrap` 仅增 `+11.9 ms` 沙箱税**，高频多轮工具调用几无感知 |
| **WSL2 PATH 污染代价**（缺失命令查找，20 轮中位） | **`7.85 ms`**（洁净 POSIX PATH，`0` 条 `/mnt/`） | — | **`247.84 ms`**（默认 `Ubuntu` PATH，`35` 条 `/mnt/`） | **35 条 `/mnt/` 目录拖慢缺失命令查找 `31.6×`（每次多耗 `+240 ms`），且导致 `/mnt/c/.../claude`、`dsh`、`npm` 跨系统串扰** |

---

## 四、长期探索基线：Windows 与 Linux 执行环境的优势互补路由

基于以上一手量化证据，EarthSeek 团队明确采用**“双轨互补、严禁跨 9P 混跑”**的长期协作原则（Stage D 持续演进）：

| 任务特征 | 推荐执行轨 | 核心依据 | 跨 OS 协作正确姿势 |
|---|---|---|---|
| **桌面应用交互、Office/GUI、Windows 专属 SDK（`.NET`/WinUI/MSIX/MSVC）、中小规模文档与轻量仓库** | **Windows 原生 NTFS 轨**（`PS 7.6.10 LTS MSI` + `rg`/`fd`/`uv` 同卷缓存） | 无需切换环境，`fd 120ms`/`rg 479ms` 已足够流畅，天然访问 Windows 原生工具与剪贴板/浏览器 | 严禁在 Windows 原生沙箱中混挂 `\\wsl.localhost\...` |
| **大仓库高频检索、多轮单测/编译循环、Python/ML 科研计算、重度 POSIX 脚本、多 Agent `git worktree` 并发与高频沙箱调用** | **WSL2 原生 `ext4` 轨**（如 `Ubuntu-24.04` `earthseek`，`bwrap` + 零 `/mnt/` PATH 污染） | `fd` 快 `7.2×`、`rg` 快 `10.3×`、Shell 派生快 `37×–247×`、`bwrap` 仅 `16.9 ms`，且彻底规避 Windows 编码与文件锁冲突 | 代码与依赖**常驻 `ext4`**（`/home/<user>/projects`），桌面 UI 仅走官方远程桥接（SSH Remote / ZCode WSL Remote / `dsh web`） |
| **确需在 Windows 与 WSL2 间同步大批量小文件** | **单流传输（`git push/bundle` 或 `tar` 管道）** | 本机实测 4,050 小文件 `cp -a` 跨 9P 逾 3 分钟未完，而 `tar` 管道仅 `21.7 s` | 优先通过 Git 仓库 / `git bundle` 同步代码，批量文件用 `tar.exe -cf - ... \| wsl -- tar -xf -` |

> **配套可复用 Skills**：本阶段与 Stage D 经过端到端验证的实践已沉淀为 [`.agents/skills/wsl2-agent-preflight/SKILL.md`](../../.agents/skills/wsl2-agent-preflight/SKILL.md) 与 [`.agents/skills/windows-wsl-dual-track-routing/SKILL.md`](../../.agents/skills/windows-wsl-dual-track-routing/SKILL.md)。
