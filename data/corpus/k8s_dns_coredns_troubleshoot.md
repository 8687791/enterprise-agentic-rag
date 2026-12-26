---
title: Kubernetes CoreDNS 解析抖动与 conntrack 排障
tags: [k8s, coredns, dns, network]
---
## 典型症状
业务日志偶发 `Temporary failure in name resolution` 或 `dial tcp: lookup xxx: i/o timeout`，延迟呈现固定 5s 尖刺（glibc 默认 DNS 超时重试间隔）。高频短连接场景下，UDP DNS 查询还会遭遇 `nf_conntrack: table full, dropping packet`。

## 根因分析
1. **ndots:5 放大效应**：K8s 默认 `ndots:5`，访问外部域名 `api.openai.com`（仅 2 个点）会先依次拼接 4 个搜索域发起 A + AAAA 共 8~10 次查询。
2. **Linux conntrack 竞态**：同一 socket 并发发送 A/AAAA UDP 包在旧内核 SNAT 时发生哈希冲突丢包，等待 5s 超时。
3. **CoreDNS 单副本瓶颈**：副本数不足或未启用 NodeLocal DNSCache 导致所有节点跨节点访问 CoreDNS Pod。

## 标准治理方案
将外部高频调用 Pod 的 `dnsConfig.options` 设为 `ndots:2`、`single-request-reopen`；部署 `NodeLocal DNSCache` 并强制 Pod 使用 TCP 与上游 CoreDNS 通信；节点内核调大 `net.netfilter.nf_conntrack_max=524288`，并将 CoreDNS HPA 最小副本设为节点数的 1/8（至少 2 副本）。
