---
title: MySQL InnoDB 死锁（ERROR 1213）定位与治理指南
tags: [mysql, innodb, deadlock, transaction, sql]
---
## 识别与日志抓取
线上出现 `ERROR 1213 (40001): Deadlock found`（内部错误码 `ERR_MYSQL_1213`）时，InnoDB 会自动回滚持有最少 undo log 的事务。立刻执行 `SHOW ENGINE INNODB STATUS\G` 查看 `LATEST DETECTED DEADLOCK` 段，重点关注 `TRANSACTION (1)/(2)` 各自持有和等待的锁类型（记录锁 `REC_NOT_GAP`、间隙锁 `GAP`、临键锁 `NEXT-KEY`）。

## 四大高频死锁模式
1. **加锁顺序不一致**：事务 A 先更新订单 `id=1` 再更新 `id=2`，事务 B 反向更新导致循环等待。
2. **唯一索引插入冲突**：并发 `INSERT ... ON DUPLICATE KEY UPDATE` 产生 S 锁升级 X 锁冲突。
3. **无索引导致的锁表/大范围间隙锁**：`WHERE` 条件未走索引会升级扫描整张聚簇索引。
4. **长事务夹杂 RPC**：事务内调用外部 HTTP/RPC 接口放大锁持有窗口。

## 根治与重试规范
- 统一按主键升序加锁更新多行记录；将事务粒度拆小，严禁在事务内发起远程网络调用。
- 业务侧必须对 `ERROR 1213` 实现最多 **3 次指数退避幂等重试**（初始 50ms，抖动 ±20%）。
