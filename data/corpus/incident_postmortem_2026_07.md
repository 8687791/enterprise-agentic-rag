---
title: 事故复盘：2026-07-04 推理服务 OOM 与重平衡级联故障
tags: [postmortem, incident, vllm, kubernetes, kafka]
---
## 事故摘要
2026 年 7 月 4 日 10:05–10:21（持续 **16 分钟**），智能客服推理集群连续触发 Pod `OOMKilled`（exit code 137），导致异步质检 Kafka 消费积压峰值达 42,000 条。

## 根因链条
1. 新版本将 vLLM `max-model-len` 从 `8192` 误调至 `32768`，同时仍沿用 `gpu-memory-utilization=0.92`，导致宿主机/容器侧 CPU 辅助内存峰值突破 cgroup limit。
2. 消费端同步阻塞等待超时，超过 `max.poll.interval.ms`，引发 Kafka 连续 Rebalance。

## 改进措施
- 恢复 `max-model-len=8192` 与 `gpu-memory-utilization=0.80`，在 CI 增加配置变更 Diff 门禁。
- Kafka 消费者上线死信队列与退避降级机制。
