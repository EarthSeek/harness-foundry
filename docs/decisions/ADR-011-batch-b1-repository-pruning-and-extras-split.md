# ADR-011：批次 B1 仓库删减、非核心辅助能力迁入 `extras/` 与回滚保护收口

- **状态**：`Accepted`
- **日期**：2026-12-23
- **关联 / 部分取代**：[`ADR-007`](./ADR-007-agent-first-step-embedded-comparisons.md)、[`ADR-008`](./ADR-008-declarative-reconciler-and-wsl-architecture.md)、[`ADR-009`](./ADR-009-three-stage-diagnose-plan-sandbox-verify.md)

## 1. 背景与问题（Context）

历经 `v1.0–v2.5` 迭代后，核心脚本目录 `scripts/` 膨胀至 9 个文件（`6,207` 行），混杂了三类不属于通用主链路的维护负担：
1. **只输出文本/配置的假后端与单机型辅助生成器留在核心 CLI**：`scripts/hf.py` 的 `verify` 内嵌了仅输出静态文本/XML 的 `wsl2-clone` 与 `windows-sandbox`，以及仅面向 Windows 家庭版的 Hyper-V DISM `.bat` 生成器，导致主入口过重且易误导用户认为它们是实时隔离执行器；
2. **高度特化于 WSL2 + Antigravity SSH 的后台脚本留在核心 `scripts/`**：`sentinel.py` 与 `wsl_agy_prewarm.py` 面向特定 WSL2/Antigravity/ZCode 场景，不必与核心 `diagnose / plan / verify` 耦合；
3. **重度可视化生成链路维护成本高于收益**：仓库维护 14 张动态生成 SVG（含单对 `n=1` A/B 图与全景图）及 `render_visuals.py` / `generate_repo_charts.py` / `audit.py` 内嵌 HTML/SVG 生成逻辑，既增加校验与维护税，也容易让次要图分散注意力；
4. **按需安全加固与默认步骤边界需明晰**：`C:\Tools\bin` 镜像与 `/inheritance:r` ACL 加固对解决 Codex 沙箱读不到 WinGet 工具很有效，但不应被视为所有 Windows 用户的默认必做步骤；
5. **`reconcile_user_drifts` 回滚缺少逐文件防覆盖校验**：`.wslconfig` 与 WorkBuddy `settings.json` 在 apply 后若被用户手动改动，旧回滚会直接用 `.hf-bak` 覆盖。

## 2. 决策内容（Decision）

1. **核心 `scripts/` 与独立 `extras/` 分层（不改 `diagnose / plan / verify` 命令名、不重写 README）**：
   - 将 Windows 家庭版 Hyper-V 探测与 `.bat` 生成器迁出 `scripts/hf.py`，独立为 [`extras/hyperv-home/enable_hyperv_home.py`](../../extras/hyperv-home/enable_hyperv_home.py) + [`extras/hyperv-home/README.md`](../../extras/hyperv-home/README.md)（完整保留原测试与 DISM 回滚命令）；
   - 删除 `windows-sandbox` 与 `wsl2-clone` 两个仅输出文本的后端；`scripts/hf.py verify` **仅保留本地验证（`--backend local`）**，传入已移除的后端名时明确报错退出码 `2` 并指明去向；
   - 将 `sentinel.py` 与 `wsl_agy_prewarm.py` 迁至 [`extras/wsl-agy/`](../../extras/wsl-agy/README.md)；鉴于本机只读探测确认已有计划任务 `HarnessFoundry-Sentinel` 指向旧路径，不在本次变更中修改宿主计划任务，在 [`scripts/sentinel.py`](../../scripts/sentinel.py) 保留极薄零写入转发脚本指向 `extras/wsl-agy/sentinel.py`，并提供更新计划任务命令由用户自主决定。
2. **图表与可视化极简化**：
   - 中英文仅保留核心实证价值最高的 2×2 张静态 SVG：`assets/charts/{zh,en}/step1_shell.svg` 与 `assets/charts/{zh,en}/step5_wsl2.svg`；
   - 删除其余 10 张 SVG、[`scripts/generate_repo_charts.py`]、[`scripts/render_visuals.py`] 以及 `scripts/audit.py` 中生成 SVG 和 HTML 的代码（保留 `audit.py` 的命令行 Markdown 对比表与终端条形图）；
   - 全部原始数据在 `data/` 中原样保留；[`bench/validate_repo.py`](../../bench/validate_repo.py) 改为校验保留的 2×2 张静态 SVG 存在、XML 有效、中文图无漏译，且图中展示数值可在 `data/comparisons/step-before-after.json` 找到精确对应值。
3. **`C:\Tools\bin` 镜像与 ACL 加固明确为按需启用**：
   - 保留完整能力与测试，并在文档与规划提示中写明：仅在 Codex 沙箱读不到工具时按需启用，非默认步骤。
4. **修复 `reconcile_user_drifts` 逐文件 SHA-256 回滚保护**：
   - 在 apply 后为 `.wslconfig` 与 `.workbuddy/settings.json` 分别记录 `post_sha256`；重复执行时保留第一次记录的原值与 `.hf-bak`；
   - 回滚时逐个文件比对：未改过的文件正常恢复并清理其 `.hf-bak`；被改过的文件保持不动、保留其 `.hf-bak` 与状态记录，并在最后抛错明确列出被跳过的文件名。
5. **测试随代码迁移并在双 OS CI 独立运行**：
   - Hyper-V Home 测试迁至 [`extras/hyperv-home/tests/test_hyperv_home.py`](../../extras/hyperv-home/tests/test_hyperv_home.py)，Sentinel / Prewarmer 测试迁至 [`extras/wsl-agy/tests/test_wsl_agy.py`](../../extras/wsl-agy/tests/test_wsl_agy.py)，在 [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml) 的 Linux 与 Windows 作业中分别独立运行；
   - 仅随已删除功能（`windows-sandbox` `.wsb` 渲染）同步移除对应单测，并在 PR 中逐个列出。

## 3. 考虑过的替代方案（Alternatives Considered）

- **方案 A（放弃）：直接删除 Hyper-V 家庭版脚本与 Sentinel/Prewarmer**
  - 二者均包含经过真机实证的不可替代排坑经验（`cmd.exe` `if (...)` 解析陷阱、动态 `/releases` 与 GCS MD5 校验），直接删除会造成知识流失，且会破坏现有计划任务。
- **方案 B（放弃）：在批次 B1 同时把主 CLI 动词改为 `check / fix / undo` 并重写 README**
  - 变更面过大不利于独立复核；留待后续独立批次推进。

## 4. 影响与约束（Consequences）

- 核心 `scripts/` 代码体积显著收敛，不再承载 SVG/HTML 渲染器或单场景生成器；
- 历史记录（`docs/archive/`、`handoffs/`、`CHANGELOG.md` 旧条目、`research/raw/`）保持不可变原貌；
- [`ADR-007`](./ADR-007-agent-first-step-embedded-comparisons.md)、[`ADR-008`](./ADR-008-declarative-reconciler-and-wsl-architecture.md)、[`ADR-009`](./ADR-009-three-stage-diagnose-plan-sandbox-verify.md) 已显式标注被本 ADR 取代的部分。
