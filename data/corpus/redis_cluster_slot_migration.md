---
title: Redis Cluster 哈希槽迁移与 MOVED/ASK 故障
tags: [redis, cluster, sre, distributed]
---
## 哈希槽与重定向原理
Redis Cluster 共划分 **16384** 个哈希槽（CRC16(key) mod 16384）。扩缩容期间槽处于迁移状态（源节点 `MIGRATING`、目标节点 `IMPORTING`）：若 key 已迁走但客户端路由表旧，返回 `MOVED`（永久刷新路由）；若 slot 正在迁移且当前 key 不在源节点，返回 `ASK`（单次重定向，先发 `ASKING` 再发请求）。

## 迁移期风险
迁移包含大 Key（如百万元素 Hash/Set）会触发 `CLUSTERDOWN` 或阻塞源节点主线程引发超时；跨槽 `MGET`、`Lua` 脚本和事务直接报错 `CROSSSLOT Keys in request don't hash to the same slot`。

## 工程规范
需同批操作的多 Key 统一使用 **Hash Tag**（如 `{user:1001}:profile` 和 `{user:1001}:cart`）落入同一槽；迁移期间避开业务高峰并限流单批 key 数量；客户端启用拓扑自动刷新（如 Lettuce `ClusterTopologyRefreshOptions`）。
