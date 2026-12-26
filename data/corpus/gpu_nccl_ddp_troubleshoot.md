---
title: 多卡训练 NCCL 超时与显存 OOM 排查指南
tags: [gpu, nccl, pytorch, training]
---
## 常见 NCCL 报错
- `NCCL WARN Call to connect returned Connection refused`：主节点 `MASTER_ADDR/PORT` 不可达或防火墙阻断，多机需指定 `NCCL_SOCKET_IFNAME=eth0`。
- `Watchdog caught collective operation timeout`：某张卡数据加载卡死、出现 NaN 或不同 rank 走到不同分支导致 `all_reduce` 永久等待。调试时开启 `TORCH_DISTRIBUTED_DEBUG=DETAIL` 和 `NCCL_ASYNC_ERROR_HANDLING=1`。

## 显存优化清单
按性价比依次开启：1) **混合精度 `bf16`**（相比 fp16 无需 GradScaler 且不易溢出）；2) **Gradient Checkpointing**（显存省 40%–60%，耗时增约 25%）；3) **梯度累积**模拟大 Batch；4) **LoRA / QLoRA** 冻结主干；5) 优化器切为 `paged_adamw_8bit` 或 DeepSpeed ZeRO-2/3。注意训练循环中严禁把带计算图的 `loss` 张量 append 到列表（必须 `.item()` 或 `.detach()`），防止显存随 step 线性泄漏。
