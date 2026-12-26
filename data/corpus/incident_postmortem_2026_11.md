---
title: 事故复盘 2026-11-19：LLM KV Cache 爆显存引发网关 ERR_GW_429 与雪崩
tags: [postmortem, incident, llm, vllm, gateway]
---
## 事故时间线与编号
- 事故编号：`INC-2026-1119`（P1，影响 19 分钟）。
- 19:05 上线新的长文档总结功能，未限制请求 `max_tokens` 与输入上下文长度，导致多条 32k 超长请求同时打入 vLLM 实例，`vllm:gpu_cache_usage_perc` 瞬时飙至 **99.4%**，触发高频 `preemptions` 抢占与 OOM 重启。
- 19:09 重启后健康探针未就绪导致下游 gRPC 出现大量 **`ERR_GRPC_14`（UNAVAILABLE）**，同时重试流量瞬时打满 API 网关令牌桶返回 **`ERR_GW_429`**。

## 根治方案
1) vLLM 部署限制 `--max-model-len 16384` 并启用 Prefix Caching，监控 KV Cache 使用率 `> 85%` 触发扩容；2) 网关按租户配置 Token 级速率限制与熔断降级（超限降级至小模型）；3) 为推理服务增加独立的 `startupProbe` 与就绪预热流量。
