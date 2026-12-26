---
title: MySQL 三大日志（Redo / Undo / Binlog）与两阶段提交
tags: [mysql, innodb, wal, database]
---
## 各自职责
- **Redo Log（InnoDB 物理日志）**：固定大小循环写，保证事务 **Durability（持久性）** 和崩溃恢复（Crash-Safe）。默认 `innodb_flush_log_at_trx_commit=1` 每次提交落盘。
- **Undo Log（InnoDB 逻辑日志）**：记录数据修改前镜像，支撑事务 **Atomicity（回滚）** 与 **MVCC 多版本读**。
- **Binlog（Server 层逻辑日志）**：追加写，支持主从复制与 **PITR 按时间点恢复**。默认推荐 `binlog_format=ROW`、`sync_binlog=1`。

## 两阶段提交（2PC）必要性
为防止 Redo Log 与 Binlog 状态不一致（导致崩溃恢复后主库与从库数据分叉），InnoDB 提交时执行：1) 写入 Redo Log 并标记 **`PREPARE`**；2) 写入 Binlog 并 fsync；3) 将 Redo Log 标记为 **`COMMIT`**。恢复时若发现 `PREPARE` 状态 Redo 且对应 XID 已完整存在于 Binlog 中，则自动提交，否则回滚。

## 双 1 配置
金融与核心订单库必须开启「双 1」（`innodb_flush_log_at_trx_commit=1` + `sync_binlog=1`），宁可损失部分吞吐也不允许丢事务。
