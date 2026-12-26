---
title: LLM KV Cache 显存计算与 PagedAttention 原理
tags: [llm, vllm, kv_cache, inference]
---
## KV Cache 显存公式
自回归解码中每层需缓存历史 Token 的 Key/Value 向量，总显存占用约为：`2 * num_layers * num_kv_heads * head_dim * seq_len * batch_size * bytes_per_elem`。使用 **GQA（Grouped-Query Attention，如 Qwen2.5/Llama3）** 可将 KV 头数压缩 4–8 倍，大幅降低长上下文显存压力。

## PagedAttention 创新
传统连续显存预分配按 `max_seq_len` 预留导致 60%–80% 内部/外部碎片。vLLM 的 **PagedAttention** 借鉴操作系统虚拟内存分页思想，将 KV Cache 切分为固定大小的 **Block（默认 16 tokens）**，通过 Logical→Physical Block Table 按需映射，将显存浪费降至 `< 4%`，同时支持 **Prefix Caching**（跨请求共享系统 Prompt 和 RAG 公共前缀）和 Copy-on-Write 并行采样。

## 常见调优参数
合理设置 `--gpu-memory-utilization 0.90`、`--max-model-len`（勿盲目设 128k 挤压并发槽位），并监控 `vllm:gpu_cache_usage_perc`；一旦超过 90% 且出现 `preemptions` 抢占，需限制最大并发或触发扩容。
