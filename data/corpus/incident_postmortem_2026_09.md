---
title: 事故复盘 2026-09-03：Kafka Rebalance 风暴与 MySQL 长事务拖垮清结算
tags: [postmortem, incident, kafka, mysql, idempotency]
---
## 事故时间线与编号
- 事故编号：`INC-2026-0903`（P0，影响 37 分钟）。
- 09:20 结算消费者批量发布升级，仍使用 Eager 分区分配策略且单批 `max.poll.records=500`，叠加下游 MySQL 慢查询使单批耗时超过 `max.poll.interval.ms`（300s），引发 **连续 Rebalance 风暴**。
- 09:28 同一时段某报表导出任务开启大事务未提交长达 42 分钟，导致 InnoDB **Undo Log History list length 飙至 620 万**，结算库快照读全面变慢。
- 09:34 部分消息重复投递，但下游扣费子系统早期未校验 `Idempotency-Key` 唯一索引，产生 18 笔重复扣款告警（事后全额冲正）。

## 整改结论
1) Kafka 强制切换 `CooperativeStickyAssignor` + 静态成员 `group.instance.id` 并降至 `max.poll.records=50`；2) 报表查询全面迁移只读从库并加长事务告警（>60s）；3) 所有账务写接口强制落地 `Idempotency-Key` 唯一约束。
