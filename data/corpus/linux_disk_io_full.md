---
title: Linux 磁盘空间耗尽与 inode 打满处置手册
tags: [linux, disk, io, runbook]
---
## 两种常见写满故障
1. **容量耗尽（No space left on device）**：`df -h` 显示 Use% 100%。常见元凶为未轮转的容器 json 日志、core dump 或被删除但仍被进程打开的幽灵文件（`lsof +L1` 查看并重启对应进程或 `truncate -s 0`）。
2. **inode 耗尽**：`df -h` 仍有剩余但 `df -i` 显示 IUse% 100%，常见于海量小文件缓存或邮件队列堆积。

## 磁盘 I/O 瓶颈排查
使用 `iostat -x 1 5` 重点看 `%util`、`await`（平均响应时间 ms）与 `r_await / w_await`；NVMe SSD 若 `await > 20ms` 且 `%util > 90%`，说明并发随机写打满或后台 fsync 风暴。使用 `iotop -oP` 定位高 IO 进程。

## 防护基线
所有应用日志必须配置 `logrotate` 或容器 `max-size: 100m, max-file: 3`；Prometheus 监控磁盘剩余 `<15%` 告警 P2、`<5%` 告警 P1，同时监控 `node_filesystem_files_free` 防止 inode 静默耗尽。
