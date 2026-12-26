---
title: vLLM 大模型在线推理部署与显存调优手册
tags: [vllm, llm, inference, gpu, pagedattention]
---
## 核心参数规范
线上部署 7B–32B 开源模型统一使用 **vLLM**（借助 **PagedAttention** 消除 KV Cache 碎片并开启 **Continuous Batching** 连续批处理）：
- `gpu-memory-utilization`: 生产默认 `0.90`，若同卡需挂载 embedding 或 rerank 小模型则降至 `0.75`。
- `max-model-len`: 按业务实际需求收紧（如 RAG 设为 `8192`），避免过长 KV Cache 预留挤占并发槽位。
- `enable-prefix-caching`: 开启共享 System Prompt 与热点文档的前缀缓存，可显著降低 TTFT（首字延迟）。

## 量化与监控
显存受限时优先使用 **AWQ 4-bit** 或 **FP8（L40/H100 推荐）** 量化；核心监控指标包括 **TTFT（目标 < 400ms）**、**ITL/TPOT（单 Token 延迟）**、**Throughput（tokens/s）** 及 `vllm:num_requests_waiting`。
