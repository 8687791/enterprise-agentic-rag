---
title: 向量检索（FAISS / Milvus）选型与运维手册
tags: [faiss, milvus, vector, embedding, rag]
---
## 选型对照
- **FAISS（单机/嵌入式）**：适合百万级以下离线去重、单节点知识库与快速原型。小规模（<10万）优先 `IndexFlatIP`（精确余弦）；十万至千万级使用 **`IVF_PQ`** 或 **`HNSW`**（`M=16, efSearch=64`）。
- **Milvus / Qdrant（分布式生产）**：适合千万级以上数据、需要实时 CRUD、标量元数据过滤（Filter）与高可用多副本的生产 RAG 场景。

## 向量一致性原则
更新 Embedding 模型版本时必须新建集合/索引全量重算向量，**严禁将不同版本模型输出的向量混入同一索引**，否则余弦相似度完全失真。
