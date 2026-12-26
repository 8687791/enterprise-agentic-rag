---
title: Kafka 消费积压与重平衡（Rebalance）治理
tags: [kafka, mq, lag, rebalance, sre]
---
## 积压排查与扩容
监控 `consumer_lag` 超过 `10,000` 条且持续 5 分钟即告警。首先确认消费端是否发生下游 DB/RPC 变慢；若单分区处理耗时过高，可临时将批量拉取改为异步工作池处理，注意**必须在所有消息成功落盘后再提交 offset**，避免丢数据。

## 防止频繁 Rebalance
将单批处理时间控制在 `max.poll.interval.ms`（推荐 `300000ms`）以内，合理下调 `max.poll.records`（如 50 条）；同时调大 `session.timeout.ms` 至 `45000ms`，减少 GC STW 引起的误踢下线。

## 死信队列（DLQ）
同一条消息消费失败超过 3 次自动路由至 `<topic>.dlq`，防止毒丸消息阻塞整个分区。
