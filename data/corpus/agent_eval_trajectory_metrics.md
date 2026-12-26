---
title: AI Agent 评测体系：轨迹、工具与拒答指标
tags: [agent, evaluation, metrics, llm]
---
## 不止看最终答案
Agentic 系统包含规划、工具调用、检索与生成多阶段，必须分层评测：
- **检索层**：`Recall@K`、`MRR@K`、`NDCG@K`（关注多跳题要求所有关键文档全部召回）。
- **工具层**：工具选择准确率（Tool Acc）、JSON Schema 合法率、参数精确匹配（EM）、以及参数校验报错后的**自修复成功率**。
- **拒答与安全层（类似 OSAL 开集拒识）**：使用 **校准集/测试集零泄露划分** 评估 ROC/AUROC、拒答准确率（TNR / Refusal Acc）、域内误拒率（FPR / False Refusal Rate）与 F1，严禁在同一份测试集上边看分数边调阈值。
- **端到端生成层**：引用标注率（Citation Rate）、忠实度（Faithfulness）与 P50/P95 延迟（区分域内生成延迟与门控早退拒答延迟）。

## 回归测试门禁
每次修改 Prompt、Embedding、Reranker 阈值或 Chunk 参数后，必须重跑基准集并对比 AUROC 与误拒率，防止“修好一题搞坏十题”。
