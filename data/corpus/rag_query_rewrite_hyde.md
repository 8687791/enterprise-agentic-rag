---
title: RAG 查询改写、多跳拆解与 HyDE 策略
tags: [rag, query_rewrite, multihop, hyde]
---
## 查询改写四大技术
1. **口语规范化与指代消解**：多轮对话中将“它怎么重启？”改写为“Redis Cluster 节点怎么安全重启？”。
2. **多跳子查询拆解（Sub-Query Decomposition）**：遇到“2026-03-18 Redis 雪崩同时引发了什么 MySQL 报错？”这类跨文档问题，拆成两个子查询并行检索，再按 RRF 去重聚合。
3. **HyDE（Hypothetical Document Embeddings）**：先让 LLM 生成一篇假设答案草稿，用草稿向量去检索真实文档，缩短短问句与长文档之间的语义鸿沟；注意在需要精确错误码的场景应与原文 BM25 合并避免幻觉污染。
4. **Step-Back Prompting**：先抽象出高层原理问题检索通用规范，再结合具体症状作答。

## 延迟与收益权衡
改写阶段务必关闭长思维链（`think=False`）并使用小模型或严格 JSON 输出（`max_tokens <= 280`），防止路由阶段拖慢首字响应。
