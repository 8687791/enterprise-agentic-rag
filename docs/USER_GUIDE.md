# Agentic RAG Studio 使用手册

本手册介绍 `enterprise-agentic-rag`（**Agentic RAG Studio v3**）的部署、日常使用、知识库维护、阈值标定、API 调用与常见问题排查。

---

## 一、环境准备与部署方式

### 方式 1：本地 Python 启动（推荐开发调试）

- **环境要求**：Python 3.11+（支持 CPU 或 GPU；嵌入与精排模型约占 1 GB 内存/显存）
- **步骤**：
  ```bash
  # 1. 克隆仓库并安装依赖
  git clone https://github.com/8687791/enterprise-agentic-rag.git
  cd enterprise-agentic-rag
  pip install -r requirements.txt

  # 2. 启动 Ollama 并拉取 LLM 模型（可替换为任意已拉取的 Ollama 模型）
  ollama serve
  ollama pull qwen3.6:27b-mtp-q4_K_M

  # 3. 启动 FastAPI 服务（首次启动自动切分 data/corpus/ 并构建 BM25 + FAISS 索引）
  export OLLAMA_BASE_URL=http://127.0.0.1:11434
  export OLLAMA_MODEL=qwen3.6:27b-mtp-q4_K_M
  export RAG_RERANK_MIN_SIGMOID=0.73
  uvicorn src.app:app --host 0.0.0.0 --port 8000
  ```
- 打开浏览器访问：**`http://127.0.0.1:8000`**。

> **离线 / 内网环境提示**：提前缓存好 `BAAI/bge-small-zh-v1.5` 与 `BAAI/bge-reranker-base` 后，设置 `HF_HUB_OFFLINE=1` 和 `TRANSFORMERS_OFFLINE=1` 即可零外网秒启动；国内下载模型可设置 `HF_ENDPOINT=https://hf-mirror.com`。

### 方式 2：Docker Compose 启动

```bash
docker compose up -d --build
```
默认映射端口为 `8020`，访问 **`http://127.0.0.1:8020`**。宿主机运行 Ollama 时容器会通过 `host.docker.internal:11434` 自动连接。

### 方式 3：远程 GPU 服务器 + 本地 SSH 安全隧道

当后端部署在无公网 Web 端口的远程 GPU 服务器上时，可在本地执行 SSH 端口转发：

```bash
ssh -N -p <SSH_PORT> -L 8000:127.0.0.1:8000 <USER>@<SERVER_HOST>
```
保持终端窗口开启，在本地浏览器访问 `http://127.0.0.1:8000` 即可加密使用（切勿将未鉴权的 `8000` 端口直接暴露到公网）。

---

## 二、四大功能视图使用说明

### 1. 智能问答台

![智能问答台](chat_studio.png)

- **提问方式**：底部输入框支持 `Enter` 发送、`Shift + Enter` 换行；初次打开也可直接点击 6 张示例卡片快速体验工具调用、多跳事故复盘、困难近域干扰拒答与纯域外拒答。
- **可点击溯源引用**：回答中的 `[1]`、`[2]` 标签支持点击，右侧对应证据切片会自动高亮并展开全文。
- **右侧 5 步 Agent 执行轨迹**：
  1. **查询改写 & 工具路由**：展示优化后的检索词、多跳子查询，以及 `Pydantic` 工具调用状态（`lookup_runbook_code` / `calculate_sla_budget`）。
  2. **BM25 + FAISS + RRF**：显示双路召回融合状态（`RRF k = 60`）。
  3. **Cross-Encoder 精排**：展示 `bge-reranker-base` 单次 Sigmoid 校准后的最高置信度（`0.000–1.000`）。
  4. **置信度门控拦截**：高于阈值标记 `PASS` 放行，低于阈值直接 `REFUSE` 早退拒答（省去 LLM 合成耗时）。
  5. **带引用答案合成**：流式返回 Markdown 回答并自动标注引用来源。
- **在线推理控制**：
  - **拒答门控阈值（`min_relevance`）**：默认使用零泄露标定值 **`0.73`**；调高更保守防误答，调低更宽松多召回。
  - **证据切片数量（`Top-K`）**：默认 `5`（可调 `1–8`）。
  - **启用 SQLite 热点缓存**：重复提问约 `0.6 ms` 秒回；修改文档或测试新阈值时建议取消勾选或清空缓存。
- **导出与主题**：支持一键复制代码/回答、导出当前对话为 Markdown（`导出对话 MD`），左下角支持一键切换浅色 / 深色模式。

---

### 2. 知识库管理

![知识库管理](kb_management.png)

- **多维检索与筛选**：顶部展示文档总数、切片总数、标签分类数与索引引擎；支持按标签芯片一键筛选及按标题 / ID / 标签实时搜索。
- **切片边界预览**：点击任意文档行的「查看切片」，在右侧抽屉查看 `title - section` 切分结果与每段 Chunk 的精确内容。
- **批量拖拽上传**：支持拖入多个 `.md` / `.txt` / `.markdown` 文件，系统会自动补充 frontmatter、按 `H2/H3` 标题切分并重建 BM25 + FAISS 索引。
- **推荐 Markdown 文档格式**：
  ```markdown
  ---
  title: Nginx 502 / 504 排障手册
  tags: [nginx, gateway, sre]
  ---
  ## 现象与原因
  描述典型错误码、日志与触发条件。

  ## 排查与处置
  给出标准排查命令与止血步骤。
  ```
- **在线新增 / 覆盖与删除**：在右上表单填入唯一 `doc_id`、标签、标题与正文即可入库（同 `doc_id` 自动覆盖重建）；点击「删除」确认后移除源文件并更新索引。

---

### 3. 评测与阈值标定

![评测与阈值标定](eval_dashboard.png)

- **零泄露标定流程**：内置 `160` 题分层基准（`data/eval_benchmark_v2.json`），严格切分为 **Calibration 80 题**（仅用于选阈值）和 **Held-out Test 80 题**（冻结验证），每份均包含 `20` 单文档 + `12` 跨文档多跳 + `8` 工具/错误码 + **`20` 困难近域技术干扰题（不在库内）** + `20` 纯域外无关题。
- **交互式阈值模拟滑块**：拖动滑块（`0.05–0.95`）即可实时重算 Test 集上的 `F1`、`域内召回 TPR`、`域外拒答 TNR`、`精确率 Prec` 与 **`困难近域误放率`**，并同步更新下方 SVG 扫描曲线指示线。
- **三层分数分布散点图**：直观展示域内（绿色）、困难近域干扰（橙色）、纯域外无关（红色）三类样本在旧阈值 `0.35` 与标定阈值 `0.73` 下的可分性。
- **四路消融与 160 题明细**：对比 `BM25-only`、`Dense-only`、`Hybrid+RRF` 与 `Hybrid+RRF+Rerank`，并支持按题型筛选查看每道题的 `Recall@5`、`MRR@5`、精排分与判定结果。

---

### 4. 历史日志与工具台

![历史日志与工具台](history_tools.png)

- **SLA 错误预算计算器（`calculate_sla_budget`）**：输入目标可用率（如 `99.95`）与统计窗口天数（如 `30`），通过 Pydantic 范围校验后返回精确允许停机分钟与秒数。
- **企业错误码速查（`lookup_runbook_code`）**：一键查询 `ERR_OOM_137`、`ERR_MYSQL_1213`、`ERR_REDIS_OOM`、`ERR_GW_429`、`ERR_GRPC_14` 等标准错误码对应的组件、根因摘要与关联 Runbook。
- **SQLite 问答审计与缓存**：支持按关键词检索历史提问、点击「详情」查看完整回答、点击「重放」一键重新送入问答台，或「清空缓存」。

---

## 三、常用环境变量配置

| 变量名 | 默认值 | 说明 |
| :--- | :--- | :--- |
| `RAG_EMBED_MODEL` | `BAAI/bge-small-zh-v1.5` | 稠密向量检索模型 |
| `RAG_RERANK_MODEL` | `BAAI/bge-reranker-base` | Cross-Encoder 精排模型 |
| `OLLAMA_BASE_URL` | `http://127.0.0.1:11434` | Ollama 服务地址 |
| `OLLAMA_MODEL` | `qwen3.6:27b-mtp-q4_K_M` | 对话与路由使用的 LLM 模型名 |
| `RAG_RERANK_MIN_SIGMOID` | `0.73` | 相关性门控拒答阈值 |
| `RAG_CHUNK_MAX_CHARS` | `520` | 单切片最大字符数 |
| `RAG_CHUNK_OVERLAP_CHARS` | `80` | 超长段落切片重叠字符数 |
| `RAG_LLM_TIMEOUT` | `120` | LLM 请求超时秒数 |
| `RAG_MAX_AGENT_STEPS` | `4` | Agent 检索与拆解最大步数 |

---

## 四、API 调用示例

### 1. 健康检查
```bash
curl http://127.0.0.1:8000/health
```

### 2. 同步问答
```bash
curl -X POST http://127.0.0.1:8000/api/chat \
  -H "Content-Type: application/json" \
  -d '{"query":"ERR_OOM_137 是什么原因？","use_cache":true}'
```

### 3. 在线入库新文档
```bash
curl -X POST http://127.0.0.1:8000/api/documents/ingest \
  -H "Content-Type: application/json" \
  -d '{
    "doc_id": "custom_runbook",
    "title": "自定义排障规范",
    "tags": ["sre", "custom"],
    "content": "## 现象\n服务响应超时。\n\n## 处理\n检查上游连接池与慢查询。"
  }'
```

### 4. 重新运行零泄露标定评测
```bash
python eval/calibrate_and_eval.py
```
运行后会更新 `reports/ablation_results.json` 与 `reports/EVAL_REPORT.md`，并在「评测与阈值标定」页面实时生效。

---

## 五、常见问题排查（FAQ）

| 现象 | 常见原因 | 解决方案 |
| :--- | :--- | :--- |
| 左下角显示 `后端离线` / `Failed to fetch` | 服务未启动或 SSH 隧道已断开 | 确认 `uvicorn` 运行中且端口转发窗口保持开启 |
| 左下角显示 `LLM 离线` | Ollama 未启动或地址错误 | 执行 `ollama serve` 并核对 `OLLAMA_BASE_URL` |
| 首次提问耗时较长（6–12s） | 模型初次加载至显存/内存的冷启动 | 属正常现象，后续热请求更快；相同问题命中缓存 ~0.6 ms |
| 导入文档后问答仍是旧结果 | 命中了 SQLite 热点缓存 | 取消勾选「启用 SQLite 热点缓存」或在历史页面清空缓存 |
| 域内问题被意外拒答 | 门控阈值调得过高或文档表述差异大 | 将滑块略微下调（如 `0.73 → 0.55`）或补充同义词章节 |
| 上传 `.md` 提示缺少 `multipart` | 依赖未装全 | 执行 `pip install python-multipart>=0.0.9` |
