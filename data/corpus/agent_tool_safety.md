---
title: AI Agent 工具调用（Tool Calling）安全与防死循环规范
tags: [agent, tool-calling, safety, mcp, pydantic]
---
## 参数校验与自修复
所有 Agent 工具入参必须通过 **Pydantic Schema** 强校验。当参数类型或取值非法时，禁止直接抛 500 中断，而应将可读报错信息回传给模型触发**有限次自修复重试（最多 2–3 次）**。

## 循环熔断与最小权限
- 必须在编排状态机中硬编码 **`max_iterations` 上限**（如 4–6 步），超过即触发降级返回。
- 涉及写数据库、删文件或发版等高危工具，必须接入 **Human-in-the-Loop** 人工审批节点或严格使用只读 AST 防火墙（如 `sqlglot`）。
