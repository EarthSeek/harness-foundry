# Windows 10/11 Home Offline Hyper-V Enabler (`extras/hyperv-home`)

> 本目录收纳自 [`scripts/hf.py`](../../scripts/hf.py) 剥离的独立辅助工具（详见 [`ADR-011`](../../docs/decisions/ADR-011-batch-b1-repository-pruning-and-extras-split.md)）。不属于核心诊断/规划主链路，按需单独使用。

## 作用

- **默认严格零写入**：被动读取注册表 `CurrentBuild.UBR` 与 `C:\Windows\servicing\Packages\`，只匹配当前/最新 Build 的 `Microsoft-Hyper-V-ClientEdition-Package*.mum`（含本机语言包与 WOW64 包），并解析 XML 清单逐一核验子包齐全，不盲扫几十个历史旧包。
- **规避经典 `cmd.exe` 解析坑**：仅在显式传 `--emit-dir` 时生成严格 CRLF、零 `if (...)` 括号块、顶层捕获 `RC=%ERRORLEVEL%`（放行 `0` 与 `3010`）、强制 `/NoRestart` 且保留 `VirtualMachinePlatform`（WSL2）的一次性 `enable-hyper-v-home.bat`。

## 用法

```powershell
# 1. 只读预检（严格零写入，输出本机状态、固定内存建议与回滚命令）
python -B -X utf8 extras/hyperv-home/enable_hyperv_home.py --lang zh

# 2. 仅在预检显示 unlockable_home_dism 且确认需要时，生成一次性 .bat（随后右键以管理员运行）
python -B -X utf8 extras/hyperv-home/enable_hyperv_home.py --emit-dir ./local-audit --lang zh
```

## 可逆回滚（保护现有 WSL2）

在管理员命令提示符执行以下两条命令并重启：

```cmd
dism.exe /Online /Disable-Feature /FeatureName:Microsoft-Hyper-V-All /NoRestart
dism.exe /Online /Enable-Feature /FeatureName:VirtualMachinePlatform /NoRestart
```

## 测试

```powershell
python -B -X utf8 -m unittest discover -s extras/hyperv-home/tests -v
```
