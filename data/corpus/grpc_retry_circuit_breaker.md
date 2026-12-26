---
title: gRPC 跨服务通信超时与重试配置手册
tags: [grpc, timeout, retry, microservices, runbook]
---
## 典型故障码 ERR_GRPC_14
`UNAVAILABLE (code 14)`（内部错误码 `ERR_GRPC_14`）多由目标 Pod 滚动发版摘除、HTTP/2 空闲连接被 NAT/防火墙切断或 CoreDNS 短暂抖动引起。

## 标准配置要求
1. 必须显式设置 `deadline/timeout`（默认读接口 `800ms`，写接口 `1500ms`），禁止无超时阻塞调用。
2. 客户端开启 Keepalive 探针（`keepalive_time_ms: 30000`, `keepalive_timeout_ms: 10000`），及时感知断链。
3. **仅幂等读接口允许自动重试**，最多 2 次；非幂等写接口重试前必须携带全局唯一 `idempotency_key`。
