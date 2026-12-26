---
title: 企业 MCP（Model Context Protocol）服务接入规范
tags: [mcp, protocol, tool, security, agent]
---
## 传输与接口标准
内部自研工具统一按 MCP 规范封装为可复用的 Tool Server：本地桌面端/CLI 工具使用 **`stdio`** 传输，团队共享微服务使用 **`Streamable HTTP / SSE`**。

## 工具设计准则
1. 工具描述（docstring）必须清晰声明适用边界与参数单位，避免模型误调。
2. 所有工具输出优先采用结构化 JSON，并包含明确的 `ok`、`error` 与追溯字段。
3. 严禁在 MCP 工具代码或日志中明文硬编码 API Key、数据库密码或用户隐私字段。
