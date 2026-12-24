# ADR-012：精简主 CLI 为 `check / fix / undo`、统一回滚实现与瘦身首页 README

- **状态**：`Accepted`
- **日期**：2026-12-23
- **关联 / 部分取代**：[`ADR-009`](./ADR-009-three-stage-diagnose-plan-sandbox-verify.md)、[`ADR-011`](./ADR-011-batch-b1-repository-pruning-and-extras-split.md)

## 1. 背景与问题（Context）

在批次 B1 完成核心脚本与图表删减后，主交互界面仍存在三项面向真实用户与轻量级 AI Agent 的摩擦：
1. **旧 `plan` 输出过重**：`hf.py plan --tier user` 会一次性向终端与 Agent 上下文倾倒十几 KB 的原始 PowerShell 脚本正文，既消耗 Token，又迫使人类或 Agent 手动复制粘贴大段脚本执行；
2. **缺少独立且低门槛的单步执行与回滚入口**：用户和轻量 Agent 需要一条简短的「检查 → 选单项执行 → 随时独立回滚」闭环；同时回滚存在三处边界缺陷（无状态文件但已有 `.hf-bak` 时误复用旧备份、工具未改过的文件被用户后改时误报回滚失败、`step4_uv_rules` 跨两项目只记第一个生成的 `AGENTS.md`）；
3. **首页 README 与 `llms.txt` 偏长**：`README.md` / `README.en.md`（约 12.5 KB）与 `llms.txt`（约 4.2 KB）将大量分步说明、实证表、口径声明和七端对照表混在首屏，增加冷启动阅读与上下文开销。

## 2. 决策内容（Decision）

1. **主入口收敛为 `check / fix / undo` 三动词，完整保留 `diagnose / plan / verify` 别名**：
   - **`check`**：默认等同 `diagnose`（严格零写）；`check --live` 等同 `verify --backend local` 并支持 `--strict`；旧 `diagnose / plan / verify` 参数、JSON 字段与退出码保持 100% 不变。
   - **`fix`**：
     - `fix`（无 `<id>`）：仅输出精简待办清单（含 `id`、作用、会改什么、是否需管理员、下一条命令），**不打印脚本正文且总输出不超过 3 KB**；
     - `fix <id>`：零写入预览该项，加 `--show` 才打印完整脚本；
     - `fix <id> --apply`：强制指定单个 `<id>`（不提供全部执行），按 `<id>` 查找不受 `--tier` 限制；对需管理员或需人工确认的项一律拒绝（退出码 `3`；项目含 `GEMINI.md`/`CODEBUDDY.md` 时提示去掉 `--target-repo` 单独处理 `uv` 而不倾倒脚本）；可执行项直接复用既有 `apply_cmd`（`try/finally` 保证中途失败仍落盘可回滚状态；`winget install` 返回 `-1978335189`/`-1978335135` 按已安装继续且不加入 `installed_pkgs`；安装/卸载类超时放宽至 16 分钟；`pwsh` 启动失败自动回退 `powershell.exe`），通过带 BOM 的 UTF-8 临时 `.ps1` 执行并删除，复查读取展开 `%VAR%` 后的最新用户级环境变量与注册表 PATH，用独立退出码区分「已完成 `0` / 已执行但仍有待办 `4`（避开参数错误 `2`） / 拒绝执行 `3` / 执行失败 `1`」。
   - **`undo`**：直接扫描 `~/.hf-state-*.json` 列出可回滚项（兼容旧版状态文件，不依赖 `plan` 是否仍列出该项，也不要求再传 `--target-repo`）；支持 `undo <id>` 预览（`--show` 看脚本）与 `undo <id> --apply` 执行；将回滚脚本提取为独立函数 `build_rollback_script(step_id)` 供 `plan` 与 `undo` 共用。回滚支持断点重试与幂等目标状态（`git config --unset` 退出 `5`、`winget uninstall` 退出 `-1978335212` 均算成功），每还原一项即更新状态文件，单项失败或因用户修改跳过时继续还原其余项并最后汇总报错；无 `post_*` 哈希的旧 `reconcile` 状态文件先将当前文件另存 `.hf-pre-undo` 并提示路径后再还原。
2. **修复三项回滚边界细节**：
   - 无状态文件但磁盘已有 `.hf-bak` 时，为 `.ripgreprc` / `.wslconfig` / WorkBuddy `settings.json` 另选不冲突的新备份路径并写入状态文件，绝不复用或删除旧 `.hf-bak`；
   - 工具未实际改动过的文件，即使后续被用户编辑，回滚时静默跳过、不报错；
   - `step4_uv_rules` 改用 `agents_created_list` 逐个记录所有跨项目生成的 `AGENTS.md`（同时兼容旧标量字段），`undo` 时逐个核验并处理全部记录。
3. **首页瘦身与详细文档外置**：
   - [`README.md`](../../README.md) 与 [`README.en.md`](../../README.en.md) 各控制在 **6 KB 以内**（一句话定位、`check/fix/undo` 三命令、AI 提示词、步骤 1 图、安全承诺、文档导航）；
   - 将移出的步骤说明、实证表、严格口径声明、七端表与步骤 5 WSL2 图完整沉淀至 [`docs/OPTIMIZATION_GUIDE.md`](../OPTIMIZATION_GUIDE.md) 与 [`docs/OPTIMIZATION_GUIDE.en.md`](../OPTIMIZATION_GUIDE.en.md)，数值与限定语一字不改；
   - [`llms.txt`](../../llms.txt) 控制在 **3.5 KB 以内**，改用 `check/fix/undo` 并强制写明「仅在用户明确同意具体 `<id>` 后才可加 `--apply`」。

## 3. 考虑过的替代方案（Alternatives Considered）

- **方案 A（放弃）：直接删除 `diagnose / plan / verify`**
  - 会破坏现有外部文档、测试及用户习惯；保留为完全兼容别名成本极低且平滑过渡。
- **方案 B（放弃）：用纯 Python 重写各步骤执行逻辑以替代 PowerShell `apply_cmd`**
  - 违背薄层与复用原则，且会形成两套行为可能分叉的实现；直接经 UTF-8-BOM 临时 `.ps1` 复用 `apply_cmd` 与共享 `build_rollback_script()` 可确保 `plan` 与 `fix`/`undo` 行为 100% 一致。

## 4. 影响与约束（Consequences）

- 首页阅读体积与 Agent 规划输出体积大幅下降，同时保留全部深度实证内容与旧命令兼容性；
- 环境变量复查通过 `hf_common.read_effective_env()` 直接读取最新用户级注册表（隔离测试下支持 `HF_PROCESS_ENV_ONLY=1` 避免污染宿主机），Windows CI 在 `powershell.exe` 5.1 与 `pwsh` 7 上各实跑一轮完整 `check → fix --apply → undo --apply` 并核验真实 `HKCU\Environment` 还原。
