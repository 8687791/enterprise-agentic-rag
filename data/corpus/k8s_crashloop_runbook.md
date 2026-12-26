---
title: Kubernetes CrashLoopBackOff 故障排查手册
tags: [kubernetes, crashloop, probe, sre]
---
## 常见触发原因
Pod 反复重启并进入 `CrashLoopBackOff` 时，按优先级检查：启动命令/镜像 Tag 错误、环境变量或 Secret 缺失、`livenessProbe` 超时阈值过短导致冷启动被误杀。

## 标准诊断流程
1. 执行 `kubectl logs <pod> --previous` 查看上一次崩溃前的最后日志。
2. 对比 `startupProbe` 与 `livenessProbe`：慢启动服务（如加载大模型权重或 JVM 初始化）必须配置独立的 `startupProbe`（建议 `failureThreshold: 30, periodSeconds: 10`），避免被 `livenessProbe` 循环杀掉。
3. 若报 `PermissionDenied` 或只读文件系统错误，检查 `securityContext.runAsUser` 与 `emptyDir` 挂载路径。

## 回滚原则
连续重启超过 5 次且影响线上可用率 ≥1% 时，立即执行 `kubectl rollout undo deployment/<name>`，先恢复业务再离线定位。
