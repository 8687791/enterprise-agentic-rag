---
title: Kubernetes HPA 弹性扩缩容规范
tags: [kubernetes, hpa, scaling, capacity]
---
## 扩容指标选型
无状态 API 服务推荐配置 CPU 利用率目标 `65%` 与自定义 QPS/延迟指标双条件触发；GPU 推理服务禁止仅依赖 CPU 指标扩容，应使用 `DCGM_FI_DEV_GPU_UTIL` 或队列等待长度（`vllm_num_requests_waiting`）。

## 防抖与冷却窗口
在 `behavior.scaleDown` 中强制设置 `stabilizationWindowSeconds: 300`，防止流量短时抖动引发反复缩容造成的冷启动延迟毛刺。扩容侧 `scaleUp.stabilizationWindowSeconds` 设为 `0` 并允许每分钟翻倍扩容（最多 +100%）。

## PodDisruptionBudget (PDB)
核心线上服务必须绑定 PDB，`minAvailable` 至少为副本数的 `60%`（或 `maxUnavailable: 1`），保证节点维护排空时不中断业务。
