---
title: Prometheus 告警规则设计与降噪最佳实践
tags: [observability, prometheus, alerting, sre]
---
## 黄金指标与 symptom-based 告警
告警应优先面向**用户可感知症状**（错误率、尾延迟、饱和度），而非单纯 CPU 超过 80% 等资源抖动。推荐围绕 RED（Rate / Errors / Duration）和 USE（Utilization / Saturation / Errors）制定规则。

## Multi-Window Multi-Burn-Rate SLO 告警
针对错误预算消耗速率设定双窗口告警：
- **P1 快烧告警（Page）**：1h 与 5m 烧毁率均 `> 14.4x`（按此速度 2 天内耗尽月度 99.9% 错误预算）。
- **P2 慢烧告警（Ticket）**：6h 与 30m 烧毁率均 `> 6x`。

## 降噪与路由治理
每条告警必须包含 `severity`、`team`、`runbook_url` 标注；配置 Alertmanager 的 `group_by`（聚合同一服务雪崩）和 `inhibit_rules`（节点宕机时抑制其上所有 Pod 告警），持续评估每周误报率，目标让无效噪音告警比例 `< 10%`。
