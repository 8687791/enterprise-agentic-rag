---
title: 分布式锁选型、租约续期与 Fencing Token
tags: [distributed, lock, redis, reliability]
---
## 常见实现误区
用 Redis `SET key uuid NX EX 30` 加锁时，有两个致命缺陷：1) **误删他人锁**：业务执行超时锁自动过期，A 醒来后直接 `DEL` 会删掉 B 的锁——必须用 **Lua 脚本校验 uuid 一致后删除**；2) **GC STW 脑裂**：A 拿到锁后发生长时间 STW，锁过期被 B 获得，A 恢复后继续写入脏数据。

## Fencing Token 防脑裂
仅靠客户端续期（Watchdog）无法彻底杜绝 STW 或网络分区导致的双写。最严谨的方案是在锁服务（如 etcd / ZooKeeper / DB 乐观锁）中颁发单调递增的 **Fencing Token（栅栏令牌）**，下游存储每次写入校验 `new_token >= stored_token`，直接拒绝旧锁持有者的过期写请求。

## 选型建议
缓存防击穿等允许极低概率重复执行的场景可用 Redis 锁 + Watchdog + Lua 解锁；涉及资金扣减、库存防超卖与 Leader 选举等强一致性场景必须使用 **etcd / ZooKeeper** 或 **数据库唯一索引 + 条件更新乐观锁**。
