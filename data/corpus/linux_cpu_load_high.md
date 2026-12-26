---
title: Linux 服务器 Load Average 飙高与 CPU 瓶颈排查
tags: [linux, cpu, performance, sre]
---
## Load 与 CPU 使用率的区别
Linux 的 Load Average 统计的是处于 **Runnable (R)** 和 **Uninterruptible Sleep (D)** 状态的任务数。因此高 Load 但 CPU Idle 高通常意味着大量进程卡在磁盘 I/O 或 NFS 挂载点（D 状态）；而高 `%usr` 说明业务计算密集，高 `%sys` 说明内核态锁竞争或上下文切换频繁。

## 四步定位法
1. `uptime` 与 `vmstat 1 5` 观察 `r`（运行队列）、`b`（阻塞队列）、`cs`（上下文切换）及 `us/sy/wa/st`。
2. `pidstat -u 1 3` 定位高 CPU 进程，`pidstat -w 1 3` 检查非自愿上下文切换 `nvcswch/s`。
3. Java/Python 服务分别用 `jstack` / `py-spy top --pid <PID>` 抓取火焰图定位热点函数。
4. 容器环境下务必检查 cgroup CFS throttling（`nr_throttled` / `throttled_time`），若 CPU limit 过低会被限流导致长尾延迟飙升。
