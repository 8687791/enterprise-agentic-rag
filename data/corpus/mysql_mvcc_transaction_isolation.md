---
title: MySQL InnoDB MVCC 与事务隔离级别详解
tags: [mysql, innodb, transaction, database]
---
## ReadView 与版本链
InnoDB 每行隐藏包含 `DB_TRX_ID`（最近修改事务 ID）与 `DB_ROLL_PTR`（指向 Undo Log 旧版本指针）。事务快照读时生成 **ReadView**（包含 `m_ids` 活跃事务数组、`min_trx_id`、`max_trx_id`、`creator_trx_id`），沿版本链寻找第一个对当前事务可见的记录，从而实现读写不互斥的无锁并发控制。

## RC 与 RR 的核心差异
- **Read Committed (RC)**：每次 `SELECT` 都重新生成新的 ReadView，可看到其他已提交事务的最新数据，无间隙锁（Gap Lock），死锁概率更低。
- **Repeatable Read (RR，MySQL 默认)**：仅在事务首次快照读时创建一次 ReadView 并在整个事务内复用；但**当前读**（`SELECT ... FOR UPDATE`、`UPDATE`、`DELETE`）会加 **Next-Key Lock**（记录锁 + 间隙锁）防止幻读。

## 长事务灾难
长时间未提交的事务会导致 Undo Log 无法被 Purge 线程回收，`History list length`（HLL）暴涨至数百万，拖慢全库快照读并撑爆表空间。监控告警阈值建议：`max_trx_duration > 60s` 预警，`> 300s` 强告警。
