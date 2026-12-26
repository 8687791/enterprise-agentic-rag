---
title: 开源大模型 LoRA / QLoRA 微调工程规范
tags: [llm, lora, qlora, sft, finetuning]
---
## 何时选 SFT vs RAG
- **RAG**：用于频繁更新的外部知识、私有企业文档、需要引用出处与可审计拒答的事实问答。
- **SFT（LoRA/QLoRA）**：用于固化输出格式（如严格 JSON / Function Call Schema）、领域专业话术与复杂推理行为。

## 推荐超参数基线
对 Qwen2.5-7B 级别模型做指令微调时，默认配置：`target_modules = all-linear`（覆盖 `q/k/v/o/gate/up/down_proj`）、`r=16, lora_alpha=32, lora_dropout=0.05`、余弦退火学习率 `1e-4`–`2e-4`（QLoRA 略高，约 `2e-4`）、BF16 混合精度、开启梯度检查点。

## 数据质量门禁
微调前必须执行：① JSON Schema 强校验过滤非法输出；② 基于向量余弦相似度去重（阈值 `0.95`）；③ 按任务类别分层切分 train/val/test，禁止模板泄露。
