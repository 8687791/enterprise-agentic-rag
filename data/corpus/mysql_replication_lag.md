---
title: MySQL 主从复制延迟排查与读写分离兜底
tags: [mysql, replication, binlog, readwrite]
---
## 关键监控指标
核心关注 `Seconds_Behind_Master` 以及基于 GTID 的 `retrieved_gtid_set` 与 `executed_gtid_set` 差值。延迟持续超过 `5 秒` 触发 P2 告警，超过 `30 秒` 触发 P1 告警。

## 典型原因与处置
1. 主库大事务（单次删除百万行或大批量导入）：改用分批 `LIMIT 5000` 小事务 + 间隔 sleep。
2. 从库单线程回放瓶颈：开启 MySQL 8.0 `binlog_transaction_dependency_tracking = WRITESET` 与并行复制 `slave_parallel_workers = 8`。
3. 强一致业务读到旧数据：支付结果、库存扣减等写后即读场景必须强制走**主库读取**（加 Hint `/*FORCE_MASTER*/`）。
