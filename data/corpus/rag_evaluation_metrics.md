---
title: 企业级 RAG 离线与在线评测指标体系
tags: [rag, evaluation, recall, mrr, faithfulness]
---
## 检索层核心指标
- **Recall@K（Hit Rate@K）**：前 K 个召回片段中命中标准证据文档的比例，衡量“找没找全”。
- **MRR@K（平均倒数排名）**：首条正确文档排名的倒数均值，衡量“排得靠不靠前”。

## 生成层与安全指标
- **Faithfulness（忠实度）**：回答中的每条事实是否都能在召回上下文中找到依据，直接衡量幻觉率。
- **Out-of-KB Refusal Accuracy（域外拒答准确率）**：知识库未覆盖的问题是否主动拒答而非编造。
- **Answer Relevance（答案相关性）** 与端到端延迟 **P50 / P95**。

## 排查漏斗
线上效果不佳时按顺序排查：① 文档切分（Chunking）→ ② 混合检索（BM25+Dense）→ ③ 交叉编码 Rerank → ④ Query 重写 → ⑤ 提示词引用约束。
