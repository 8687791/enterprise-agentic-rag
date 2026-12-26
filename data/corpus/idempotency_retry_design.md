---
title: 高可靠接口幂等性与指数退避重试规范
tags: [api, idempotency, retry, distributed]
---
## 幂等性四大模式
网络超时导致客户端无法确定服务端是否已执行成功，因此所有非 GET 写接口（扣款、下单、工单创建）必须设计幂等：
1. **全局 Idempotency-Key + 唯一索引**：客户端生成 UUID 随请求传递，服务端将 key 与执行结果写入去重表或 Redis（TTL 24h），重复请求直接返回首次结果。
2. **状态机 CAS 条件更新**：`UPDATE orders SET status='PAID' WHERE id=? AND status='PENDING'`，检查影响行数为 1。
3. **Token 令牌机制**：提交前先申请一次性令牌，执行前原子删除。

## 重试风暴防护
禁止无限制立即重试！必须使用 **Exponential Backoff + Full Jitter**（`sleep = random(0, min(cap, base * 2^attempt))`），设置重试预算（单次请求重试率不超过总流量 10%），并在请求链路上配置重试截止期限（Deadline Propagation）。仅对超时/502/503/429 等瞬态错误重试，400/401/403/404 严禁重试。
