# Enterprise Agentic Corrective RAG (`Agentic RAG Studio`)

面向研发 / SRE 运维排障与 AI 工程知识库的 **Agentic Corrective RAG** 全栈智能问答系统。集成了 **混合检索（jieba BM25 + FAISS）**、**RRF 排序融合**、**Cross-Encoder 单 Sigmoid 校准精排**、**零泄露门控拒答**、**Pydantic 强校验工具调用与自修复**，以及零外部 CDN 依赖的 **4 视图交互式 Web 控制台**。

![Agentic RAG Studio 评测与分布总览](docs/dashboard_preview.png)

> 完整部署、使用、自定义入库、环境变量与排障说明请查看：**[📖 使用手册（docs/USER_GUIDE.md）](docs/USER_GUIDE.md)**

---

## 界面实拍预览

| 智能问答台（工具调用 + 引用高亮） | 知识库管理（60 篇 / 152 Chunks） |
| :---: | :---: |
| ![智能问答台](docs/chat_studio.png) | ![知识库管理](docs/kb_management.png) |

| 评测与交互式阈值标定器（`0.35 → 0.73`） | 历史日志与 Pydantic 工具沙盒 |
| :---: | :---: |
| ![评测与阈值标定](docs/eval_dashboard.png) | ![历史日志与工具台](docs/history_tools.png) |

---

## 核心特性

- **结构感知切片**：基于 Markdown `H2 / H3` 标题边界切分，并自动注入 `文档标题 - 章节名` 语义前缀，内置 **60 篇**云原生 / 分布式 / 数据库 / 可观测 / 安全 / LLM / RAG 中文技术文档与跨文档事故复盘（共 **152 Chunks**）。
- **双路混合检索 + RRF 融合**：`jieba` 分词 BM25（精准命中错误码如 `ERR_OOM_137` 与事故编号）+ `BAAI/bge-small-zh-v1.5` FAISS 向量检索，采用 `RRF (k=60)` 无量纲排序融合。
- **Cross-Encoder 精排与双 Sigmoid 修复**：使用 `BAAI/bge-reranker-base` 交叉编码精排；初始化显式设置 `activation_fn=torch.nn.Identity()` 避免 `sentence-transformers` 内部重复 Sigmoid 导致的分数压缩问题。
- **零泄露阈值标定门控**：构建 **160 题分层基准**（80 Calibration + 80 Held-out Test，含 40 道不在库内的困难近域技术干扰题），严格在 Calibration 集标定门控阈值（`0.35 → 0.73`）并在 Test 集冻结验证。
- **Agentic 工具路由与自修复**：支持 `lookup_runbook_code`（企业错误码速查）与 `calculate_sla_budget`（SLO 允许停机预算计算），通过 Pydantic Schema 校验与有界重试自修复防参数幻觉。
- **4 视图可视化控制台（`static/index.html`）**：
  1. **智能问答台**：SSE 实时状态机轨迹、可点击 `[1]` 溯源引用高亮、可调拒答阈值滑块、Markdown 导出、深浅色主题切换。
  2. **知识库管理**：标签筛选、拖拽上传 `.md/.txt`、在线编辑入库、删除并自动重建 BM25 + FAISS 索引、切片边界预览抽屉。
  3. **评测与阈值标定看板**：交互式阈值模拟滑块、SVG 扫描曲线、三层分数分布散点图、四路消融对比与 160 题明细筛选。
  4. **历史日志与工具台**：SQLite 问答审计/缓存重放与清空、交互式 Pydantic 工具沙盒。

---

## 系统架构

```mermaid
flowchart LR
    U[用户提问] --> R[Query Rewrite &<br/>Pydantic 工具路由]
    R --> T{是否需调用工具?}
    T -- 是 --> TL[lookup_runbook_code /<br/>calculate_sla_budget]
    T -- 否 --> H
    TL --> H[混合检索:<br/>jieba BM25 + FAISS]
    H --> RRF[RRF 融合 k=60]
    RRF --> CE[bge-reranker-base<br/>Identity Logit + 单次 Sigmoid]
    CE --> G{top_score >= 0.73?}
    G -- 否 --> RF[门控早退: 主动拒答<br/>~1.3 - 1.6s]
    G -- 是 --> LLM[Ollama LLM 合成<br/>带方括号溯源引用]
    LLM --> UI[FastAPI + SSE<br/>Agentic RAG Studio]
    RF --> UI
```

---

## 实测基准结果（60 篇 / 152 Chunks / 160 题零泄露评测）

### 1. 四路检索消融对比（80 道域内题）

| 方案 | Recall@5 (%) | 单跳 | 多跳 | 工具 | MRR@5 | 检索 P50 (ms) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `BM25-only` | **97.50** | 100.0 | 91.67 | 100.0 | 0.9604 | 0.5 |
| `Dense-only` | 95.42 | 100.0 | 84.72 | 100.0 | 0.9458 | 3.1 |
| `Hybrid + RRF` | 97.08 | 100.0 | 90.28 | 100.0 | **0.9854** | 3.7 |
| `Hybrid + RRF + Rerank`（单路截断） | 94.58 | 100.0 | 81.94 | 100.0 | 0.9667 | 37.7 |

> **工程观察**：在 60 篇文档规模下，`Hybrid + RRF` 将 `MRR@5` 从 `0.9604`（BM25）和 `0.9458`（Dense）提升至 **`0.9854`**。同时单路 Cross-Encoder 将 15 个切片截断至 Top-5 时，部分多跳题会被主文档多个切片挤掉次文档（线上 Agent 通过多跳子查询拆解缓解）。

### 2. 零泄露阈值标定前后对比（Held-out Test 80 题）

| 阈值 | F1 (%) | 平衡准确率 (%) | 拒答准确率 TNR (%) | 域内误拒 FNR (%) | 困难近域误放 FAR (%) | 纯域外误放 FAR (%) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| 旧默认 `0.35` | 98.77 | 98.75 | 97.5 | 0.0 | 0.0 | 5.0 |
| **标定最优 `0.73`** | **100.0** | **100.0** | **100.0** | **0.0** | **0.0** | **0.0** |

- Calibration 集（80 题）旧阈值 `0.35` 的误放率（`FAR`）为 `7.5%`（`F1 = 96.39%`）；标定为 `0.73` 后，Calibration 与 Held-out Test 的 **`AUROC` 均为 `1.0`**。

### 3. 32 轮真实端到端对话实测（`qwen3.6:27b-mtp-q4_K_M`）

- 域内正常作答：**`24 / 24`**（单跳 10/10 · 多跳 8/8 · 工具 6/6）
- 域外成功拒答：**`8 / 8`**（4 困难近域 + 4 纯域外，门控拦截耗时 ~1.3–1.6s）
- 引用标注率：**`95.83%`** ｜ 工具调用成功率：**`100.0%`** ｜ 端到端延迟：P50 `4624.6 ms` / P95 `11286.2 ms`

完整报告见 [`reports/EVAL_REPORT.md`](reports/EVAL_REPORT.md)。

---

## 快速启动

### 方式一：本地 Python 启动

1. **安装依赖**（建议 Python 3.11+）：
   ```bash
   pip install -r requirements.txt
   ```
2. **启动 Ollama 并拉取模型**（或通过环境变量指向任意兼容服务）：
   ```bash
   ollama serve
   ollama pull qwen3.6:27b-mtp-q4_K_M
   ```
3. **运行服务**（首次启动会自动切分 `data/corpus/` 并构建 BM25 + FAISS 索引）：
   ```bash
   export OLLAMA_BASE_URL=http://127.0.0.1:11434
   export OLLAMA_MODEL=qwen3.6:27b-mtp-q4_K_M
   export RAG_RERANK_MIN_SIGMOID=0.73
   uvicorn src.app:app --host 0.0.0.0 --port 8000
   ```
   浏览器打开 `http://127.0.0.1:8000` 即可使用。

### 方式二：Docker Compose 启动

```bash
docker compose up -d --build
```
访问 `http://127.0.0.1:8020`。

### 运行单元测试与重新标定评测

```bash
pytest -q tests/
python eval/calibrate_and_eval.py
```

---

## 核心 API 接口

| 方法 | 路径 | 说明 |
| :--- | :--- | :--- |
| `GET` | `/health` | 健康检查（文档/切片数、模型、Ollama 状态、默认阈值） |
| `POST` | `/api/chat` | 同步问答（支持 SQLite 热点缓存） |
| `POST` | `/api/chat/stream` | SSE 流式问答（实时推送 `step / plan / retrieval / delta / done`） |
| `GET` | `/api/documents` | 列出知识库全部文档及标签统计 |
| `GET` | `/api/documents/{doc_id}` | 查看单篇文档及其切片边界 |
| `POST` | `/api/documents/ingest` | 在线新增 / 覆盖 Markdown 文档并更新索引 |
| `POST` | `/api/documents/upload` | 批量上传 `.md / .txt` 文件并重建索引 |
| `DELETE` | `/api/documents/{doc_id}` | 删除文档并重建索引 |
| `GET` | `/api/eval` | 返回 160 题分层标定与消融 JSON 数据 |
| `GET/DELETE` | `/api/history` | 查询 / 清空 SQLite 问答历史与热点缓存 |
| `GET/POST` | `/api/tools`, `/api/tools/test` | 工具清单与 Pydantic 校验沙盒 |

---

## 目录结构

```text
enterprise-agentic-rag/
├── data/
│   ├── corpus/                 # 60 篇企业 SRE / 云原生 / AI 技术 Markdown 文档
│   ├── build_corpus.py         # 初始 26 篇语料生成脚本
│   ├── expand_corpus_v2.py     # v2 扩容 34 篇语料脚本
│   ├── build_benchmark_v2.py   # 160 题零泄露分层基准生成脚本
│   └── eval_benchmark_v2.json  # 160 题评测集（80 校准 + 80 留出测试）
├── eval/
│   ├── run_ablation.py         # v1 50 题消融脚本
│   └── calibrate_and_eval.py   # v2 零泄露阈值标定 + 32 轮端到端对话评测
├── reports/
│   ├── EVAL_REPORT.md          # 评测与标定报告
│   └── ablation_results.json   # 完整评测与阈值扫描曲线数据
├── src/
│   ├── config.py               # 全局配置（含标定阈值 0.73）
│   ├── chunker.py              # 标题感知 Markdown 切片器
│   ├── retriever.py            # jieba BM25 + FAISS 混合检索与 RRF 融合
│   ├── reranker.py             # bge-reranker-base（Identity + 单次 Sigmoid）
│   ├── agent_graph.py          # Agentic 状态机与 Pydantic 工具校验自修复
│   └── app.py                  # FastAPI + SSE 后端服务
├── docs/
│   ├── USER_GUIDE.md           # 完整部署、使用与排障手册
│   ├── chat_studio.png         # 智能问答台实拍
│   ├── kb_management.png       # 知识库管理实拍
│   ├── eval_dashboard.png      # 交互式阈值标定曲线实拍
│   ├── dashboard_preview.png   # 三层分数分布与消融对比实拍
│   └── history_tools.png       # 历史日志与工具台实拍
├── static/
│   └── index.html              # Agentic RAG Studio v3 控制台（零外部 CDN）
├── tests/
│   └── test_rag_pipeline.py    # 核心单元测试
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
└── LICENSE                     # MIT
```

## License

[MIT](LICENSE)
