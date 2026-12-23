# WSL2 & Antigravity Sentinel + Parallel Pre-Warmer (`extras/wsl-agy`)

> 本目录收纳自 `scripts/` 迁出的 WSL2 / Antigravity 专项辅助脚本（详见 [`ADR-011`](../../docs/decisions/ADR-011-batch-b1-repository-pruning-and-extras-split.md)）。核心诊断与规划仍留在 `scripts/hf.py` 与 `scripts/reconcile.py`。

## 包含工具

1. **[`sentinel.py`](sentinel.py)**：默认严格只读、零写入、零 WSL 冷启的便携哨兵；仅在显式开启 `--write-state` / `--allow-prewarm` / `--allow-zcode-reap` 时持久化状态、在 Antigravity 版本更新且目标发行版已在运行时触发并行预热，或在 `ZCode.exe` 确认已退出时回收闲置 ZCode WSL 守护内存。
2. **[`wsl_agy_prewarm.py`](wsl_agy_prewarm.py)**：20 路 HTTP `Range` 并行预热器，解决弱网单流 `storage.googleapis.com` 限速导致的 Antigravity SSH 远端服务端更新超时与 `plugin_bin/` 安装转圈问题（含 ELF / `Content-Length` / SHA-256 / GCS MD5 校验、先备份后替换与原子 `mv`）。

## 用法

```powershell
# 1. 严格零写入只读干跑（不写状态、不唤醒已停止 WSL）
python -B -X utf8 extras/wsl-agy/sentinel.py --once

# 2. 手动按需并行预热指定 WSL2 发行版的 Antigravity 远端服务端与插件二进制
python -B -X utf8 extras/wsl-agy/wsl_agy_prewarm.py --distro <Distro> --user <user> --mode all

# 3. 计划任务干跑预览 / 注册 / 卸载（均需显式 --approve 才落地）
python -B -X utf8 extras/wsl-agy/sentinel.py --install-task
python -B -X utf8 extras/wsl-agy/sentinel.py --uninstall-task
```

## 兼容转发与迁移已有计划任务

- 为避免破坏已注册旧路径的 Windows 计划任务 `HarnessFoundry-Sentinel`，仓库在 [`scripts/sentinel.py`](../../scripts/sentinel.py) 保留了极薄的零写入转发脚本指向 `extras/wsl-agy/sentinel.py`。
- 如需将已有计划任务改指新路径，可按需手动运行（先导出备份再更新，或直接运行 `--install-task --approve`）：

```powershell
$repoRoot = (Resolve-Path .).Path
$pyw = (Get-Command pythonw.exe).Source
$act = New-ScheduledTaskAction -Execute $pyw -Argument "`"$repoRoot\extras\wsl-agy\sentinel.py`" --once --write-state --allow-prewarm --allow-zcode-reap"
Set-ScheduledTask -TaskName 'HarnessFoundry-Sentinel' -Action $act
```

## 测试

```powershell
python -B -X utf8 -m unittest discover -s extras/wsl-agy/tests -v
```
