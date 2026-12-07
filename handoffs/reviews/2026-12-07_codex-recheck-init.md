# Codex 快速复核记录 — Phase 0.5

**2026-12-07 · 结论：保留 Block。** 按[初审报告](2026-12-07_codex-review-init.md)的两个关闭条件复核。B-02 通过，B-01 仅余一项，由 Antigravity 修订。Phase 1 尚未启动。

| 项目 | 复核结果 | 依据 |
|---|---|---|
| B-01 · 被动清点 | 待修订一行 | 已核对六款 Harness 的 B1/B2 入口。Profile 计时、Codex MXC 探测、DSH 服务与会话内命令均已移至单独授权的 B2；CC Switch 开关变更已移至 Phase 2。剩余问题位于 [验证计划](../../docs/VALIDATION_PLAN.md) L60 的 WSL 行。 |
| B-02 · 源头脱敏 | 通过 | [验证计划](../../docs/VALIDATION_PLAN.md) L44–66 明确了 Git 三键、代理设置状态、用户名布尔值、目录隔离状态、配置白名单及四类缺失状态。独立使用纯内存样本，将六个标记分别放入 Git 认证头、代理口令、MCP 认证头、WorkBuddy API Key、CC Switch OAuth 值和用户名。按契约生成的命令输出与四列摘要中均检出 0 个标记。该测试验证文档契约，未读取宿主真实配置。 |

## B-01 唯一剩余项

[验证计划](../../docs/VALIDATION_PLAN.md) L45 明确要求 B1 不启动任何本地服务，L60 却把 `wsl --status`、`wsl -l -v` 列入静态清点。微软 WSL 客户端源码中的 `Status()` 和 `ListDistributionsHelper()` 都会创建 `SvcComm`。它通过本地 COM 激活 WSL 服务，服务原先停止时可能因此启动。此结论来自上游源码，本机服务状态及实际触发情况均未探测。[WSL 客户端实现](https://github.com/microsoft/WSL/blob/master/src/windows/common/WslClient.cpp) · [服务连接实现](https://github.com/microsoft/WSL/blob/master/src/windows/common/svccomm.cpp) · [WSL 服务文档](https://github.com/microsoft/WSL/blob/master/doc/docs/technical-documentation/wslservice.exe.md)

**关闭条件**：Antigravity 将上述两条命令从 B1 移出。B1 可读取现有 WSL 安装或发行版注册元数据，以及 `.wslconfig` 是否存在和白名单键；运行状态记 `not_tested`。若确需运行状态，再列入单独授权的 B2。复核修订后的文字即可判定，无需在本机运行 WSL。

按用户决定，本轮只新增本记录并更新[状态台账](../../STATUS.md)，由 Antigravity 修改验证计划。
