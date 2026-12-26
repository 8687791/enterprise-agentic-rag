---
title: 大模型后训练对齐指南（SFT / DPO / GRPO）
tags: [llm, sft, dpo, alignment]
---
## SFT 与偏好对齐的区别
**SFT（监督微调）**教会模型遵循指令格式、工具 Schema 与领域语气，需对 Prompt 部分做 **Loss Masking（labels=-100）** 只计算助手回复损失。但 SFT 无法显式惩罚“看似流畅实则编造或冗余”的坏回答，因此需要偏好对齐。

## DPO 与 GRPO 选型
- **DPO（Direct Preference Optimization）**：无需单独训练 Reward Model 与 PPO 复杂采样，直接基于成对偏好数据 `(prompt, chosen, rejected)` 优化闭式目标，显存和稳定性远优于 PPO，但对离线数据分布敏感（易发生长度偏置和似然下降）。
- **GRPO（Group Relative Policy Optimization）**：取消 Critic 网络，对同一 Prompt 采样 G 组输出并用**可验证奖励（代码单测、JSON Schema 通过、数学答案精确匹配）**做组内归一化优势估计，极适合推理与工具调用强化。

## 数据质量铁律
对齐阶段“质量远大于数量”：严格按模板/实体做**防泄露隔离切分**，使用 FAISS/MinHash 去重，避免测试集近重复样本虚高指标。
