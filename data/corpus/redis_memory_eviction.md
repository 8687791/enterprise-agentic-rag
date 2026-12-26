---
title: Redis 内存满（OOM）与 Key 淘汰策略规范
tags: [redis, oom, memory, cache, runbook]
---
## 报错特征与策略矩阵
当客户端报 `OOM command not allowed when used memory > 'maxmemory'`（内部错误码 `ERR_REDIS_OOM`）时，说明已达内存上限且 `maxmemory-policy` 为 `noeviction`。
- **纯缓存集群**：统一配置 `allkeys-lru` 或 `allkeys-lfu`（推荐热冷分明业务使用 `allkeys-lfu`）。
- **分布式锁 / 会话集群**：必须与业务缓存物理隔离，保持 `noeviction` 并严格配置 TTL。

## 大 Key 与热 Key 诊断
使用 `redis-cli --bigkeys` 或 RDB 离线分析扫描超过 `1MB` 的 String 或元素数大于 `10,000` 的 Hash/ZSet；删除大 Key 时严禁使用 `DEL`，必须使用异步 **`UNLINK`** 避免阻塞主线程。

## 过期时间规范
所有缓存 Key 禁止永久不过期；批量写入必须给 TTL 添加随机抖动（如 `base_ttl + random(0, 300)` 秒）以防缓存雪崩。
