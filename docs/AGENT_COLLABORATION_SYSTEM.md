# EarthSeek 高效率、高质量、省 Token 的多 Agent 协作体系

本规范将本仓库的全部学术实证、官方能力与团队本机验证沉淀为一套可直接落地的日常协作体系，核心目标是在**不降低模型等级、不降低思考强度、不牺牲安全边界**的前提下，同步拉高任务完成质量、压低端到端耗时与真实 API 账单。

---

## 一、核心原则（四条铁律）

1. **实证优先于猜测与文档**：命令真实退出码、代码库实际实现与一手测试输出高于一切历史文档或模型口头宣称（`EV-T05`）。
2. **省钱靠“稳缓存 + 降轮次 + 控扇出”，绝不靠“降模型 + 砍记忆 + 有损压缩”**：Prompt Cache 读写占据真实 API 账单约 80%（重构成本约 87%），而工具输出表面仅占约 6%（`EV-T01`–`EV-T04`）。
3. **单主责执行 + 异构独立审查**：不为了并行而盲目堆叠多 Agent；关键里程碑与高风险变更由另一款独立 Harness 在干净上下文中按交接单审计，消除单一会话的“自我总结盲区”与对齐偏差（已在 Phase 0.5 实战验证，一轮即抓出 `B-01`/`B-02`/`CH-01` 等实质隐患）。
4. **上下文靠仓库文件流转，绝不依赖聊天记录**：任何新会话或新接入 Agent 仅读 `AGENTS.md` + `STATUS.md` + 对应交接单即可在 2 分钟内无损接力。

---

## 二、真正省 Token 的五大高杠杆机制（真实计费口径）

| 机制 | 实证依据（见 [`EVIDENCE_LEDGER.md`](../research/EVIDENCE_LEDGER.md)） | 团队日常操作守则 |
|---|---|---|
| **1. 死守 Prompt Cache 前缀不击穿** | 5m/1h 缓存写读价差达 12.5×–80×；中途变更模型、工具定义或触发 `/compact` 立即重写全段前缀（`EV-T01`） | 单个任务中途**不切模型、不开关 `/fast`、不热插拔 MCP/插件**；走偏尝试优先用 **`/rewind`** 截断回已命中前缀，绝不滥用 `/compact`；绝不人为压低自动压缩阈值（`EV-T03`） |
| **2. 裁减无用工具前缀与重型 MCP** | 23 个工具中 18 个未调用却占 31% 成本；36 工具重型检索 MCP 常驻吃 11.4K+ 前缀且调用增 42%（`EV-T08`） | 凡内置工具/本地 CLI 能干的绝不走 MCP；关闭闲置 MCP、保持延迟加载（Tool Search）、不为低频 MCP 设 `"eager": true`；代码导航优先低 Schema 原生 LSP |
| **3. 严控子 Agent 派生与并发上限** | 无约束子 Agent 令成本暴涨 **3.0×–14.2×** 且成功率无增益，且 76% 子 Agent 提示词漏传安全禁令（`EV-T04`） | **默认单 Agent 推进**；仅在大规模只读调研或明确独立模块时才派生子 Agent，设并发上限（如 Codex `max_concurrent_threads_per_session = 2`），且每次派生必须**显式重申核心约束与完成标准** |
| **4. 压低轮次：批处理 + 内置工具 + `rg`/`fd`** | Windows 单次 PS 7.7 冷启 ~1.04s、PS 5.1 ~0.64s，多轮零碎 Shell 同时叠加 O(T²) 全量前缀重读（本机 Phase 3A 实测） | 读/改优先内置工具；检索优先 `rg`/`fd`（配 `.ripgreprc` 防超长行爆上下文）；>5 文件批处理写单次 `python -X utf8` 或用旗舰模型原生 PTC/Code Mode（单步查询禁用 PTC，`EV-T07`）；单测只跑最小受影响用例 |
| **5. 极简高信噪比规则文件** | `/init` 自动长文档诱导每任务多跑 2.45–3.92 步校验、反增 20%–23% 成本；精简契约缩中位耗时 28.64%（`EV-T05`） | 用户级全局守则保持极简（≤15 行防试错硬规则）；仓库根 `AGENTS.md` 严格 `<100 行`（顶条写“代码与实测优先于文档”），用 `CLAUDE.md`（`@AGENTS.md`）桥接且不建重复 `GEMINI.md`/`CODEBUDDY.md` |

> **账单核对统一口径**：评估任何优化是否真省钱时，必须按供应商精确字段拆分 `input`、`cache_write`、`cache_read`、`output`（注意 OpenAI Responses 的 `input_tokens` **包含**缓存部分须扣除后再算普通输入费，Anthropic `input_tokens` **已排除**缓存创建与读取；见 [`VALIDATION_PLAN.md`](VALIDATION_PLAN.md)），绝不以“原始工具输出 Token 削减率”冒充省钱。

---

## 三、六款 Harness 场景路由与异构协作闭环

### 1. 场景路由矩阵（按工作负载选最顺手的入口，不强求一款通吃）

| 日常工作场景 | 推荐首选 Harness 与执行域 | 关键协作要点 |
|---|---|---|
| **复杂项目规划、多文档架构整理、跨仓重构** | **Antigravity** / **Claude Code** / **Codex**（大仓重负载优先 WSL2 ext4） | 先 `/plan` 对齐再动手；全程锁定旗舰模型与思考强度保缓存；并行改造用 `git worktree` |
| **异构独立代码/文档审查（强烈推荐）** | **主执行与审查使用不同 Harness**（例如 Antigravity 主建 → **Codex** 独立审查，或反之） | 审查方在全新独立会话仅凭仓库文件 + 交接单审计，输出 `Blocker / Challenge / Suggestion` 落盘 `handoffs/reviews/`，不直接覆盖原稿 |
| **大批量 PDF/Markdown/数据提取与低峰批跑** | **DSH**（`Standard`/`PTC` + `workspace-write`，离线批跑可用非高峰时段）或单次 `python -X utf8` 脚本 | 绝不逐文件循环调 Shell；`0.2.2-rc.1` 长会话避免 Auto+PTC；离线分析按需关联网搜索防 `$0.75/1K` 计费 |
| **超长上下文仓库探索与阶段性目标推进** | **ZCode**（`@Explore` 只读探索 + `/goal` + WSL 远程开发） | `@Explore` 不注 `AGENTS.md` 上下文极轻；远程 WSL 工作结束后跑 `zcode stop --json` 回收内存 |
| **Windows 本地办公、多模态文档预览与 IM 联动** | **WorkBuddy 桌面端**（Windows 原生域） | 单一任务关闭“智能体团队管理”；先定工作目录再下发任务 |
| **Windows 原生软件/桌面交互任务** | **Antigravity App** / **Codex Desktop** / **WorkBuddy 桌面端** | 严禁开 Turbo / `danger-full-access`；Windows 沙箱严禁混挂 `\\wsl.localhost` |

### 2. 标准化多 Agent 协作闭环（四步法）

```text
[1. 仓库冷启动] 读取 AGENTS.md + STATUS.md + 目标专题/ADR（不依赖聊天记录）
        │
        ▼
[2. 单主责推进] 拆分清晰步骤 → 先只读清点/备份原值 → 受控改动 → 机器可验证自检（退出码/脱敏/链接）
        │
        ▼
[3. 异构独立审查] 写入 handoffs/<REVIEW>_HANDOFF.md → 独立 Harness 输出 Blocker/Challenge/Suggestion 至 handoffs/reviews/
        │
        ▼
[4. 闭环与沉淀] 逐项关闭 Blocker → 实测验证 → 更新 STATUS.md & EVIDENCE_LEDGER.md（重大取舍落盘 ADR）
```

---

## 四、高质量与安全底线门禁（不可妥协）

1. **完成定义（DoD）必须可机器验证**：任何“已完成”宣称必须附带真实命令退出码、功能验证输出或哈希/链接/脱敏自检结果；仅输出计划或未执行验证一律不视为完成。
2. **源头脱敏与最小权限采集**：环境体检和日志归档遵循字段白名单（禁 `git config --global --list`、禁打印代理 URL 原值与通配环境变量、路径一律占位符化、原始快照放 `.gitignore` 排除的 `local-snapshots/`）。
3. **多并发隔离契约**：同一仓库并行 ≥2 个 Agent 必须使用 `git worktree`；`.git/objects`、`UV_CACHE_DIR`、`sccache` 可共享，`.venv`、`CARGO_TARGET_DIR` 与跨 OS SQLite WAL 严禁共享。
4. **安全与变更可逆红线**：保留 OS 沙箱与杀毒保护；高危递归删除与不可逆配置变更须有显式确认与原值备份；对未证实的结论显式标注 `研究基线 / 待核查` 或 `证据不足`。

---

## 五、团队长期迭代与兼容性矩阵共建流程

团队成员完成本机升级改造或遇到新回归时，按以下轻量方式回流仓库即可持续演进：
1. **贡献兼容快照**：按 [`VALIDATION_PLAN.md`](VALIDATION_PLAN.md) Bucket B1 四列脱敏格式（`入口 | 版本来源 | 结果 | 证据范围`）补充不同 Win11 Build / 用户名 / 网络环境下的实测记录；
2. **更新证据与版本窗口**：每条新发现同步登记至 [`research/EVIDENCE_LEDGER.md`](../research/EVIDENCE_LEDGER.md)，明确区分“官方事实 / 本机实测 / 团队选择”并注明观察版本号；
3. **淘汰过时规避项**：当上游新版彻底修复某缺陷（经实机复核）时，及时将其移出 L1 必做并记入历史状态，防止过时补丁长期残留。
