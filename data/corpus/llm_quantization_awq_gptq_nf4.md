---
title: 大模型量化方案对比（FP16 / BF16 / INT8 / NF4 / AWQ / GPTQ）
tags: [llm, quantization, vllm, inference]
---
## 训练与推理量化选型
- **QLoRA / INT4-NF4（NormalFloat4）**：针对正态分布权重设计的 4-bit 信息论最优分位量化，结合双重量化（Double Quant），7B 模型微调显存从 BF16 LoRA 的 ~18 GB 降至 ~12 GB，推理仅需 ~5.4 GB。
- **LLM.int8()**：推理时对离群特征动态拆分 FP16/INT8 混合矩阵乘，显存省约 40%，但**动态离群值分解 kernel 开销显著**，单请求解码吞吐反而远低于 NF4 与 AWQ。
- **AWQ（Activation-aware Weight Quantization）**：通过激活分布保护约 1% 显著权重通道，几乎无损压缩至 4-bit，搭配 Marlin kernel 在 vLLM 中吞吐极高，是生产 4-bit 推理首选。
- **GPTQ**：基于二阶 Hessian 近似逐层补偿量化误差，适合离线校准部署，但校准集分布偏移可能影响特定代码/数学能力。

## 生产部署经验
显存充足优先 **BF16**（精度无损、吞吐稳定）或 **FP8（H100/L40S 原生支持）**；显存受限（如单卡 24G 跑 32B 模型）首选 **AWQ 4-bit + Marlin**，尽量避免在线生产用 `LLM.int8()`。
