# ADR-003：将 PowerShell 7.6 LTS 与 7.7 STS 版本及安装形态兼容性列为开放待研究事项，不预设结论

- **状态**：`Accepted (Updated 2026-12-07: Team Baseline = 7.6.10 LTS MSI Verified; Pure Engine Comparison Open)`
- **日期**：2026-12-07（Phase 3A/3B 本机实证闭环后更新）
- **证据来源**：R3/R4 交叉核验（`C-02`）、[`research/topics/powershell-7.6-vs-7.7.md`](../../research/topics/powershell-7.6-vs-7.7.md) 及本机 Phase 3A/3B 实测（[`docs/PHASE3A_EMPIRICAL_REPORT.md`](../PHASE3A_EMPIRICAL_REPORT.md)）

## 1. 背景与问题

R3 与 R4 在 PowerShell 7.6 vs 7.7 及 MSI vs MSIX 问题上存在显著分歧：
- **R3** 引用 `openai/codex#32060`（1312 错误），强硬要求卸载微软商店 MSIX 版 `pwsh.exe`，并用 `winget install --id Microsoft.PowerShell --source winget --installer-type wix` 安装 MSI 版。
- **R4** 经核查微软官方文档与上游 Issue 发现：① PowerShell **7.7.0**（2026-11-10 GA，STS/.NET 11）官方 Windows 发布包**已不再提供 MSI**，官方包形态为 MSIX/Store 与 ZIP（另有 `dotnet tool` 等其他渠道）；② **7.6.10 LTS**（支持至 2028-11）才是 7.6 的安全水位（低于 7.6.10 受 `CVE-2026-121675` 影响）；③ Codex `#26803` 单机复现显示 `0.148.0` 对 MSIX 和 MSI 绝对路径均成功（注：未在 `0.146/0.147` 重测 MSI，强归因限该窗口），`#18937` 指向 `WindowsApps` alias 发现机制；④ DSH `#14642`（PSReadLine 提示）与 `#12783`/`#8991`（`0xC0000142`）均不可归因于 PowerShell 7.7 或 7.6 引擎版本本身；⑤ 截至 2026-12-07 公开检索范围内，未见可信的 `7.6.10` vs `7.7.0` AI Harness 端到端 A/B 数据。

## 2. 决策内容（Phase 3A / 3B 闭环实证更新）

1. **团队兼容性推荐基线：PowerShell `7.6.10` LTS（MSI 安装包，`C:\Program Files\PowerShell\7\`）**：
   - **明确推荐依据（严禁误归因）**：并非“已证明 7.6 引擎比 7.7 更快”（事实上本机 Phase 3B 实测 `7.6.10 MSI / .NET 10.0.15` 单次冷启中位 `1,240.0 ms`，高于 Phase 3A 的 `7.7.0 MSIX / .NET 11.0.0` 约 130–196 ms），而是基于三项确凿实证事实：① LTS 生命周期至 2028-11 且修补 `CVE-2026-121675`（A 级）；② Phase 3A/3B 本机闭环实测证实：在 Win11 `26100.4652` + Codex `0.174.0-alpha.17` `elevated` 沙箱下，每用户 MSIX 版 `pwsh 7.7.0` 100% 报 **`CreateProcessAsUserW failed: 5`**，切换至 `7.6.10 LTS (MSI)`（`BUILTIN\Users` & `ALL APPLICATION PACKAGES: ReadAndExecute`）后 **5/5 全部转为 ExitCode `0`**（含裸 `pwsh.exe` PATH 直调与沙箱内 UTF-8 无损读取 `True/17`，且直接命中 DSH 第一优先路径）；③ 对团队成员，一键安装官方 `PowerShell-7.6.10-win-x64.msi` 零手工配置成本（切勿运行不带版本的 `winget --installer-type wix`，因 7.7 已无 MSI）。
2. **保留 `7.7.0` 支持路径，不将其定性为“禁止版本”**：
   - 偏好留用 `7.7.0` 的成员可通过升级 Win11 `26100.9278+` 启用 Codex MXC，或解压官方 `PowerShell-7.7.0-win-x64.zip` 至标准可读目录并置于 PATH 靠前位置解决 `elevated` ACL 冲突。
3. **继续保持 7.6 vs 7.7 纯运行时性能开放状态与实验隔离铁律**：
   - 严禁将“7.6 vs 7.7 发行运行时组合（含 .NET 10/11）”与“安装封装形态（MSI/MSIX/ZIP）”混为一个实验；若未来确需比较纯运行时性能，须用同架构 self-contained ZIP 绝对路径隔离测试。

## 3. 考虑过的替代方案

- **照搬 R3 直接把“卸载 MSIX、强制安装 MSI”写入 L1** — 拒绝。在 PS 7.7 取消 MSI、且 Codex 0.148+ 已修复部分沙箱回归的背景下，该硬性操作证据不充分，易误导用户不必要地降级 PowerShell。
- **直接将 R4 的“保守基线建议 7.6.10 LTS”写死为最终团队结论并关闭研究** — 暂不提前定案。保留本机实测与必要验证空间，待 Phase 1/3 获取真实 EarthSeek 工作站兼容数据后再正式升格决策状态。

## 4. 影响与约束

- 所有 Harness 文档中涉及 `pwsh` 路径与 MSIX 的条目均同步标注为 `Open-Research / Needs-Local-Check`。
- 当用户已使用 7.6 旧补丁（`<7.6.10`）时，仅从 A 级安全事实出发提醒 `CVE-2026-121675`，不混杂未经证实的性能宣称。
