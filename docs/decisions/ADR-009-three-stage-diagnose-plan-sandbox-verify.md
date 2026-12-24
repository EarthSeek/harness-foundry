# ADR-009: 统一三阶段产品形态（Diagnose → Plan / Dry-Run → Sandbox Verify）

- **状态**：`Accepted`（**部分内容已于 2026-12-23 分别被 [`ADR-011`](./ADR-011-batch-b1-repository-pruning-and-extras-split.md) 与 [`ADR-012`](./ADR-012-cli-check-fix-undo-and-slim-readme.md) 取代**）
- **被 ADR-011 取代的部分**：
  - `verify` 中只输出文本/配置的 `wsl2-clone` 与 `windows-sandbox` 两个后端已删除；
  - Windows 家庭版 Hyper-V 动态预检与 `.bat` 生成器已自 `scripts/hf.py` 移至独立目录 [`extras/hyperv-home/`](../../extras/hyperv-home/README.md)；
  - `scripts/hf.py verify` 仅保留本地验证（`--backend local`），传入已移除后端名时报错并指明去向；
- **被 ADR-012 取代的部分**：
  - 主命令入口由 `diagnose / plan / verify` 精简为 `check / fix / undo`（`check --live` 等同 `verify --backend local`，`fix` 列表 `<=3 KB` 且单步 `--apply` 复用既有脚本，`undo` 独立读 `~/.hf-state-*.json` 且与 `plan` 共用 `build_rollback_script()`）；旧 `diagnose / plan / verify` 保留为兼容别名（参数、JSON 字段与退出码不变）；
  - 首页 `README.md` / `README.en.md`（`<=6 KB`）与 `llms.txt`（`<=3.5 KB`）改为 `check / fix / undo` 精简入口，完整分步说明、实证表、口径声明、七端表与步骤 5 对比图移至 [`docs/OPTIMIZATION_GUIDE.md`](../OPTIMIZATION_GUIDE.md) 与 [`docs/OPTIMIZATION_GUIDE.en.md`](../OPTIMIZATION_GUIDE.en.md)。
- **日期**：2026-12-21
- **关联**：[`ADR-001`](./ADR-001-project-positioning-thin-layer.md)、[`ADR-007`](./ADR-007-agent-first-step-embedded-comparisons.md)、[`ADR-008`](./ADR-008-declarative-reconciler-and-wsl-architecture.md)

## 1. 背景与问题（Context）

到 `v2.3.0` 为止，仓库已经沉淀了高可靠性的只读审计（`audit.py`）、声明式期望状态收敛（`reconcile.py`）、零唤醒哨兵（`sentinel.py`）、断继承 ACL 修复（`apply.ps1`）以及双系统真实 OS 沙箱评测（`run_codex_ab_bench.py`）。

然而在面向**真实普通用户与轻量级 AI Agent（Flash / Mini / 端侧小模型）**的端到端交付中，暴露出三类结构性摩擦：
1. **长教程不等于优雅产品**：新用户与轻量 Agent 需要从多个脚本和长文档中拼装执行顺序，容易出现跳步、遗漏备份或在不了解副作用前触碰管理员权限；
2. **递进式选择权不够显性**：很多用户只想先体验“零 UAC 用户态舒适区”，验证有效后再决定是否进入系统级 ACL 加固或 WSL2 双轨；
3. **缺少统一的可选沙箱先行验证层**：用户在改动主力机之前，往往希望按机器条件选择本地非破坏校验、WSL2 临时克隆、Windows Sandbox（`.wsb`）或 Hyper-V 虚拟机；尤其是占主流的 **Windows 10/11 家庭版** 用户，网传 Hyper-V 启用脚本普遍存在盲扫几十个历史旧版 `.mum` 报错以及 `cmd.exe` 解析陷阱（`if (...)` 未转义括号、非延迟展开吞掉 `%ERRORLEVEL%`）。

## 2. 决策内容（Decision）

1. **推出薄封装统一三动词入口 [`scripts/hf.py`](../../scripts/hf.py)**（零重写、纯标准库、直接复用 `audit.py` / `reconcile.py` / `hf_common.py` / `playbooks.json`）：
   - **`diagnose`**：严格零写入、零 WSL 冷启、零 PII；输出本机现状、递进分层欠缺项与全部可用沙箱验证后端；
   - **`plan`**：严格零改动；支持 `--tier all | p0 | user | admin | wsl2 | harnesses`，输出精确命令、备份方案、精确回滚与验收命令，强制把递进式选择权交还用户；
   - **`verify`**：支持 `--backend auto | local | wsl2-clone | windows-sandbox | hyperv-vm`，默认零写入，仅在显式传 `--emit-dir` 时落盘生成物（`.wsb` 或家庭版一次性 `.bat`）。
2. **内置通用 Windows 10/11 家庭版 Hyper-V 动态预检与安全生成器**：
   - 自动读取本机注册表 `CurrentBuild.UBR` 与 `C:\Windows\servicing\Packages\`，精准匹配最新/对应 Build 的 `Microsoft-Hyper-V-ClientEdition-Package*.mum`（含本机语言资源与 WOW64 包），解析 XML 清单逐一核验全部子包齐全；
   - 动态生成严格 CRLF、**零 `if (...)` 括号块**、顶层捕获 `RC=%ERRORLEVEL%`（放行 `0` 与 `3010`）、强制 `/NoRestart` 且保护 `VirtualMachinePlatform`（WSL2）的一次性 `.bat`，同时附带可逆回滚命令与按主机内存自适应的固定内存/增强会话配置建议。
3. **重塑 README 首页与 `llms.txt`**：以「Diagnose → Plan → Sandbox Verify」三阶段产品界面替代长教程叙事，同时完整保留所有内嵌实证对比 SVG 与七端专页。

## 3. 考虑过的替代方案（Alternatives Considered）

- **方案 A（放弃）：重写一套独立重型 CLI 框架并引入第三方依赖**
  - 违背 `ADR-001` 薄层定位，破坏零依赖与冷缓存零写入保障。
- **方案 B（放弃）：仅靠长篇文档和长提示词教轻量 Agent 拼装多个脚本**
  - 在裸机与小模型上容错差，容易出现幻觉参数或跳过用户确认。

## 4. 影响与约束（Consequences）

- 现有 `audit.py`、`reconcile.py`、`sentinel.py`、`apply.ps1` 与 4 项 Skills 接口保持 100% 向后兼容；
- `scripts/hf.py` 的 `diagnose`、`plan` 与无 `--emit-dir` 的 `verify` 均纳入双系统 CI 的冷缓存 `sys.addaudithook` 严格零写入门禁；
- 家庭版 Hyper-V `.bat` 生成器纳入跨平台单元测试，以自动化回归永久封堵 `if (...)` 括号块与 `%ERRORLEVEL%` 解析期展开两类 `cmd.exe` 缺陷。
