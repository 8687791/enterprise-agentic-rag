---
title: 事故复盘 2026-05-14：CoreDNS conntrack 丢包引发连锁 502 与 HPA 抖动
tags: [postmortem, incident, coredns, nginx, hpa]
---
## 事故时间线与编号
- 事故编号：`INC-2026-0514`（P1，影响 22 分钟，受影响网关订单接口）。
- 14:10 外部营销流量突增 3 倍，订单服务新建短连接访问支付网关域名，因 K8s 默认 `ndots:5` 放大 DNS 请求 8 倍。
- 14:13 节点 `nf_conntrack` 表打满丢包，触发大量 5s DNS 超时，上游响应耗时飙升触发 **Nginx 504/502 异常**。
- 14:16 Nginx 错误率上升触发客户端风暴重试，同时 CPU 因等待超时上下文切换加剧触发 **HPA 剧烈扩缩容抖动**。

## 根因与改进项
根因为短连接未开 Keep-Alive、未部署 NodeLocal DNSCache 且 Nginx 重试放大了流量。改进措施：1) 全站切换 `ndots:2` 并落地 NodeLocal DNSCache；2) 客户端强制 HTTP 长连接池 + 指数退避带 Jitter；3) HPA 增加 `stabilizationWindowSeconds: 300` 冷却窗口。
