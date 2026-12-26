---
title: RabbitMQ 消息堆积与流控阻塞处置指南
tags: [rabbitmq, mq, sre, runbook]
---
## 报警与阻塞原因
RabbitMQ 队列深度持续增长或消费者速率骤降，常见原因包括：1) 消费者发生异常死循环/nack requeue 风暴；2) `prefetch_count` 过大导致单个慢消费者囤积大量未确认消息；3) Broker 触达 `vm_memory_high_watermark`（默认 0.4）或磁盘阈值触发 Flow Control 阻塞生产者。

## 标准处理流程
先检查管理面板 `Unacked` vs `Ready`：`Unacked` 高说明消费者处理慢或未正确 ACK；`Ready` 高说明消费者数量不足或宕机。临时止血可将 `prefetch_count` 调至 `10–50`，对不可恢复毒丸消息配置 **Dead Letter Exchange (DLX)** 与 `x-delivery-limit`（Quorum 队列），禁止无限 `requeue=true`。

## 可靠性规范
生产队列优先使用 **Quorum Queue** 替代 Classic 镜像队列；开启 Publisher Confirms + `mandatory` 标志防消息静默丢失；对长耗时 AI 推理任务应将任务持久化到 DB 后异步回调，避免消费端超时断连触发重复投递。
