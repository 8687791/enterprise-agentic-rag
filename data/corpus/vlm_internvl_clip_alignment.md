---
title: 多模态视觉语言模型（CLIP / BioMedCLIP / InternVL）实践要点
tags: [vlm, mllm, clip, multimodal]
---
## 双塔对比模型 vs 生成式 MLLM
- **CLIP / PLIP / BioMedCLIP（冻结特征双塔）**：前向速度极快、显存开销小、Embedding 几何空间清晰，非常适合大规模候选池检索、零样本分类以及**开集主动学习（OSAL）中的非参 VLM 几何先验拒识**。
- **InternVL2.5 / Qwen2.5-VL（自回归 MLLM）**：具备细粒度指令理解、OCR 和语义推理能力，但推理延迟远高于双塔。工程上推荐**漏斗式级联**：先用冻结双塔/几何指标快速筛选有界候选池，再用确定性解码（`temperature=0`）的 MLLM 做高价值语义核验，可大幅降低冷启动耗时。

## 特征归一化与域偏移
计算跨模态相似度前务必执行 **L2 归一化**，注意温度系数缩放；医疗/病理等垂直域优先选用领域预训练骨干（如 BioMedCLIP、PLIP）而非通用自然图像 CLIP。
