# 原始研究资产清单（Raw Research Archive Manifest）

本目录完整、逐字节保留项目初始化前的四份原始深度研究资产（未对原始文件内容做任何删改或编辑）。所有 SHA-256 均在整理归档前后双重校验一致。

## 1. 归档映射与完整性校验

| 编号 | 归档文件名 | 原文件名 | 格式 | 字节数 | 原始修改时间 | SHA-256 | 引用 / 附件统计 |
|---|---|---|---|---:|---|---|---|
| **R1** | `2026-12-07_R1_windows-agent-environment-dual-track-architecture.md` | `Windows AI Agent 执行环境优化.md` | Markdown（含内嵌 Base64 图表） | 765,216 | 2026-12-07 03:54:38 | `251B5683BFD9E280D2D4CA27E8448C4DD97D5CE5B552F5F06EA0121AC6263625` | 137 条 Works cited URL；4 张内嵌 PNG 图表 |
| **R2** | `2026-12-07_R2_execution-layer-tooling-and-governance.md` | `Windows 多 Agent 二期深度研究.md` | Markdown（含内嵌 Base64 图表） | 829,203 | 2026-12-07 04:02:01 | `4AE8D7936D840A61B58D35691EBCABF03031F32A5ECBFE6FF7BDAC5C134A62B0` | 243 条 Works cited URL；6 张内嵌 PNG 图表 |
| **R3** | `2026-12-07_R3_windows-native-minimal-optimization.md` | `Windows 多 Agent 二期深度研究 (1).md` | Markdown（含内嵌 Base64 图表） | 440,827 | 2026-12-07 04:02:02 | `EB24644A660EF714F822BD233F21EDB7E87A8279A9FF24487EF72AC7733C65C5` | 136 条 Works cited URL；5 张内嵌 PNG（3 张复用图表 + 2 个公式图） |
| **R4** | `2026-12-07_R4_reuse-and-powershell-7.6-7.7-verification.raw.json` | `7.7 专项核查` | Deep Research 原始导出 JSON（无扩展名原件补 `.raw.json`） | 241,400 | 2026-12-07 04:22:04 | `A6AB24CAB06F21281FCD7920EF9894F57CF6149F2B9BBC2F2B6E7B4AC639FF31` | 38 组正文引用 + 1 条来源脚注（共 20 条去重 URL）、74 条 `source_searches` |

> **命名纠偏说明**：
> - `R3` 原文件名 `Windows 多 Agent 二期深度研究 (1).md` 属于浏览器/文档导出重名后缀，其实际标题为《Windows 下六款 AI Agent 高效执行与防试错完整优化报告》，内容是对 R1/R2 的 Windows 原生极简收束与关键纠偏（详见其 7.4 节），故命名为 `R3_windows-native-minimal-optimization`。
> - `R4` 原文件 `7.7 专项核查` 无扩展名且为单行 JSON，归档时保留其原始字节不变，并额外在 [`../derived/R4_reuse-and-powershell-7.6-7.7-verification.md`](../derived/R4_reuse-and-powershell-7.6-7.7-verification.md) 提供无损提取的 Markdown 可读版（正文中的 `[1][2]` 为按文末编号列表查找的文本标记，而非逐句可点击超链接，完整对应文末 20 条原始引用来源）。

## 2. Agent 低开销读取行号指南（避免读取 Base64 图片浪费上下文）

R1–R3 文件体积大主要是文末内嵌了数行数十万字节的 Base64 PNG 字符串。后续 Agent 如需溯源原报告正文或 `Works cited`，请按以下行号区间精准读取：

| 档案 | 总行数 | 正文区间 | Works cited 区间 | Base64 图片区间（读取正文时跳过） |
|---|---:|---|---|---|
| **R1** | 661 | `L1–L514` | `L515–L654` | `L655–L661` |
| **R2** | 585 | `L1–L328` | `L329–L574` | `L575–L585` |
| **R3** | 566 | `L1–L418` | `L419–L557` | `L558–L566` |
| **R4** | 1（raw JSON） | 请直接阅读派生版 [`R4_reuse-and-powershell-7.6-7.7-verification.md`](../derived/R4_reuse-and-powershell-7.6-7.7-verification.md) | 见派生版文末 References（1–20） | 无 |

## 3. 维护规范

- **只增不改**：`research/raw/` 中的已归档文件视为不可变历史证据（immutable archive），禁止直接编辑原文。
- 新增外部研究或新批次深度调研报告时，沿用 `YYYY-MM-DD_R<N>_<short-slug>.<ext>` 命名并追加本清单。
