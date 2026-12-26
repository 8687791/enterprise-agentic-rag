---
title: MySQL 索引设计与慢查询优化规范
tags: [mysql, index, explain, performance]
---
## 联合索引设计原则
严格遵循**最左前缀原则**：把高选择性、等值查询字段放左侧，范围查询（`>`、`<`、`BETWEEN`）字段放最右侧。对高频查询尽量设计**覆盖索引**（`Extra: Using index`），消除回表 I/O。

## 常见索引失效陷阱
1. 在索引列上使用函数或表达式计算（如 `WHERE DATE(created_at) = '2026-05-01'` 应改写为范围比较）。
2. 字符串字段发生隐式类型转换（如 `phone = 13800001111` 应加引号）。
3. 前导通配符 `LIKE '%abc'` 无法走 B+ 树索引，需引入倒排索引或 Elasticsearch。

## 慢查询监控与门禁
线上 `long_query_time` 统一设置为 `200ms`。上线前 SQL 必须经 `EXPLAIN` 审查，`type` 原则上禁止为 `ALL`（全表扫描），`rows` 预估扫描行数不得超过 `50,000` 行；大表 DDL 变更统一通过 `gh-ost` 在线执行。
