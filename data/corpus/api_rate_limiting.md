---
title: API 网关限流、熔断与 429 错误治理规范
tags: [gateway, ratelimit, 429, circuit-breaker, api]
---
## 限流算法选型
企业统一 API 网关支持三种算法（触发后返回 HTTP `429 Too Many Requests`，对应错误码 `ERR_GW_429`）：
- **令牌桶（Token Bucket）**：默认用于对外 OpenAPI，允许短时突发流量（`burst = 2 * rate`）。
- **滑动窗口（Sliding Window）**：用于按租户/UID 精确配额防刷。
- **并发信号量（Concurrency Limit）**：专用于 LLM/GPU 推理类慢接口，严格限制同时在途请求数。

## 客户端重试与退避
收到 `429` 后必须读取响应头 `Retry-After`，按**带抖动的指数退避（Exponential Backoff with Full Jitter）**重试，最多 3 次；禁止无间隔死循环重试造成重试风暴。

## 熔断降级参数
当下游接口 30 秒内错误率超过 `20%` 且样本数 ≥ `50` 时，断路器切换至 `OPEN` 状态 15 秒，返回降级缓存或友好提示；之后进入 `HALF_OPEN` 放行 5 个探测请求。
