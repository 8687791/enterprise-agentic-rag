---
title: TCP TIME_WAIT 堆积与临时端口耗尽调优
tags: [network, tcp, linux, performance]
---
## 现象与成因
高频短连接调用方出现 `Cannot assign requested address` 或 `EADDRNOTAVAIL`，`ss -s` 显示数万个 `TIME_WAIT`。原因在于主动关闭方在四次挥手后需等待 `2MSL`（Linux 默认 60s），短连接每秒超 500 次就可能耗尽默认临时端口范围（`32768-60999`，约 28232 个）。

## 正确调优方式
1. **首选应用层方案**：开启 HTTP Keep-Alive 连接池或 gRPC 长连接复用，从根源消除短连接。
2. **内核参数辅助**：扩宽临时端口范围 `net.ipv4.ip_local_port_range = 10240 65535`，启用 `net.ipv4.tcp_tw_reuse = 1`（仅对主动发起连接的客户端安全），调大 `net.core.somaxconn = 4096` 与 `net.ipv4.tcp_max_syn_backlog = 8192`。
3. **禁止参数**：Linux 4.12+ 已移除 `tcp_tw_recycle`，在 NAT 环境下会导致大面积丢包，严禁在旧系统开启。
