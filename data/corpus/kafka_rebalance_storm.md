---
title: Kafka 消费者组 Rebalance 风暴排查与调优
tags: [kafka, mq, distributed, performance]
---
## 症状与危害
消费延迟（Consumer Lag）锯齿状飙升，日志频繁刷屏 `Revoking previously assigned partitions` 与 `Attempt to heartbeat failed since group is rebalancing`。Rebalance 期间默认 Stop-The-World（Eager 协议），导致全组暂停消费并引发重复处理。

## 三大常见触发原因
1. **单批处理耗时超过 `max.poll.interval.ms`**（默认 300s），消费者线程未及时调用 `poll()` 被踢出组。
2. **GC STW 或网络抖动导致超过 `session.timeout.ms`**（默认 45s），心跳线程失联。
3. **动态扩缩容或 Pod 滚动发布** 触发无谓分区重分配。

## 根治配置
升级分配策略为 **CooperativeStickyAssignor**（增量协作式重平衡，避免全局停顿）；为消费者配置静态成员身份 `group.instance.id` 结合 `session.timeout.ms=45000`，滚动重启时无需立即触发 Rebalance；调小 `max.poll.records`（如 100→20）并确保耗时推理逻辑异步解耦或调大 `max.poll.interval.ms`。
