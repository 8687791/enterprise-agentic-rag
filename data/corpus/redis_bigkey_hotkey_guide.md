---
title: Redis BigKey 与 HotKey 识别及治理方案
tags: [redis, cache, performance, sre]
---
## 定义与危害
- **BigKey**：String 值大于 10KB（告警线 1MB），或 Hash/List/Set/ZSet 元素数量超过 5000。会造成网络带宽打满、单线程阻塞、内存倾斜及主从同步抖动。
- **HotKey**：单个 Key 的 QPS 超过 5,000–10,000（如秒杀商品、热点配置），打爆单分片 CPU 与网卡。

## 发现工具
离线 RDB 分析使用 `rdb_bigkeys`；在线低开销扫描使用 `redis-cli --bigkeys --i 0.1`（`-i` 休眠防止压垮实例）或 `redis-cli --hotkeys`（需开启 LFU 策略）。严禁在生产环境执行 `KEYS *`。

## 治理手段
1. **BigKey**：拆分为分片子 Key（如 `hash:{id}:bucket_{0..15}`），删除时严禁 `DEL`，必须使用异步 **`UNLINK`** 或 `SCAN` 分批渐进删除。
2. **HotKey**：启用 **本地二级缓存**（Caffeine / Guava，TTL 5–30s），或将热点 Key 随机加后缀复制为多份（`hotkey:1..N`）分散到不同 Cluster 分片读。
