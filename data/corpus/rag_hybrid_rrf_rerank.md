---
title: RAG 混合检索、RRF 融合与 Cross-Encoder 精排校准
tags: [rag, retrieval, rerank, rrf]
---
## 为什么需要双路混合检索
- **BM25（词法稀疏检索）**：对专有错误码（`ERR_OOM_137`）、函数名、版本号、日期和精确缩写命中极准，但无法解决同义改写（如“容器被杀” vs “OOMKill”）。
- **Dense Vector（稠密向量检索）**：捕获语义相似性与跨表述召回，但对罕见 ID 与精确数字串不敏感。
二者互补后送入 **RRF（Reciprocal Rank Fusion）**：`score(d) = Σ 1 / (k + rank_i(d))`（常取 `k=60`），仅依赖排名而非原始分数，彻底避免 BM25 无界分值与 Cosine [-1, 1] 的量纲冲突。

## Cross-Encoder 精排与双 Sigmoid 陷阱
双塔 Embedding 无法做 Query-Doc token 级交叉注意力，必须用 Cross-Encoder（如 `bge-reranker-base`）精排 Top-15→Top-5。
**关键踩坑**：`sentence-transformers` 的 `CrossEncoder.predict()` 内部默认可能自动叠加 Sigmoid！若业务代码再做一次 `sigmoid(raw)`，会发生**双重 Sigmoid 压缩**（负分被压到 `0.50` 附近，彻底丧失拒答区分度）。正确做法是初始化时显式传入 `activation_fn=torch.nn.Identity()` 获取真实 logit，再统一做单次 Sigmoid 校准。
