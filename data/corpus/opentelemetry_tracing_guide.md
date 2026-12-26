---
title: OpenTelemetry 分布式链路追踪接入规范
tags: [observability, opentelemetry, tracing, sre]
---
## 上下文传播与 W3C 标准
所有 HTTP / gRPC / Kafka 服务统一采用 **W3C Trace Context**（请求头 `traceparent` / `tracestate`）透传 `trace_id` 与 `span_id`。日志框架（JSON 结构化日志）自动注入 `trace_id`，实现「指标异常 → Trace 慢 Span → 日志堆栈」一键联动排障。

## 采样策略
100% 全量采样成本高昂，生产环境推荐 **Tail-Based Sampling（尾部采样）**：在 OpenTelemetry Collector 内存缓冲完整链路后，**100% 保留**包含 `ERROR` 状态、慢请求（`latency > 2s`）以及重点租户的链路，其余正常流量按 1%–5% 比例采样。

## LLM / RAG 专用 Span 规范
Agentic RAG 管线需为每个节点记录自定义 Span 属性：`rag.query.rewritten`、`rag.retriever.bm25_hits`、`rag.rerank.top_score`、`rag.gate.refused`、`llm.tokens.prompt`、`llm.tokens.completion`，以便精准定位延迟瓶颈究竟在检索、精排还是大模型首字生成（TTFT）。
