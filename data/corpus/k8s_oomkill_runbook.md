---
title: Kubernetes OOMKill (Exit Code 137) 排查与处置手册
tags: [kubernetes, oom, memory, sre, runbook]
---
## 现象与判定标准
当 Pod 容器退出码为 `137` 且 `kubectl describe pod` 的 `Last State.Reason` 显示 `OOMKilled`（对应内部错误码 `ERR_OOM_137`）时，说明容器进程触达 cgroup `memory.max` 限制被 Linux 内核 OOM Killer 强制终止。

## 根因排查步骤
1. 检查 `resources.limits.memory` 是否与 JVM 堆或 Python 进程峰值匹配：Java 服务必须设置 `-XX:MaxRAMPercentage=75.0`，禁止无上限 `-Xmx` 吃光容器内存。
2. 对比 `container_memory_working_set_bytes` 与 `memory_limit` 曲线，确认属于瞬时流量尖峰还是慢性内存泄漏。
3. Python/PyTorch 服务需警惕 `DataLoader` 多进程 `num_workers` copy-on-write 内存膨胀与缓存字典未设 TTL 导致的泄漏。

## 应急处置与长期治理
- **应急**：先执行 `kubectl set resources` 临时将 `limits.memory` 上调 30%–50%，并保留上一个被杀容器的 `pprof`/`jmap` dump。
- **治理**：开启 HPA/VPA 基于内存水位弹性扩容；为在线推理服务配置 `GOMEMLIMIT` 或最大并发请求上限。
