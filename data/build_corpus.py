"""Build 26 enterprise R&D/SRE technical Markdown docs and a 50-question RAG evaluation benchmark."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CORPUS_DIR = ROOT / "data" / "corpus"
BENCHMARK_PATH = ROOT / "data" / "eval_benchmark.json"

DOCS: dict[str, str] = {
    "k8s_oomkill_runbook": """---
title: Kubernetes OOMKill (Exit Code 137) 排查与处置手册
tags: [kubernetes, oom, memory, sre, runbook]
---
## 现象与判定标准
当 Pod 容器退出码为 `137` 且 `kubectl describe pod` 的 `Last State.Reason` 显示 `OOMKilled`（对应内部错误码 `ERR_OOM_137`）时，说明容器进程触达 cgroup `memory.max` 限制被 Linux 内核 OOM Killer 强制终止。

## 根因排查步骤
1. 检查 `resources.limits.memory` 是否与 JVM 堆或 Python 进程峰值匹配：Java 服务必须设置 `-XX:MaxRAMPercentage=75.0`，禁止无上限 `-Xmx` 吃光容器内存。
2. 对比 `container_memory_working_set_bytes` 与 `memory_limit` 曲线，确认属于瞬时流量尖峰还是慢性内存泄漏。
3. Python/PyTorch 服务需警惕 `DataLoader` 多进程 `num_workers` copy-on-write 内存膨胀与缓存字典未设 TTL 导致的泄漏。

## 应急处置与长期治理
- **应急**：先执行 `kubectl set resources` 临时将 `limits.memory` 上调 30%–50%，并保留上一个被杀容器的 `pprof`/`jmap` dump。
- **治理**：开启 HPA/VPA 基于内存水位弹性扩容；为在线推理服务配置 `GOMEMLIMIT` 或最大并发请求上限。
""",
    "k8s_crashloop_runbook": """---
title: Kubernetes CrashLoopBackOff 故障排查手册
tags: [kubernetes, crashloop, probe, sre]
---
## 常见触发原因
Pod 反复重启并进入 `CrashLoopBackOff` 时，按优先级检查：启动命令/镜像 Tag 错误、环境变量或 Secret 缺失、`livenessProbe` 超时阈值过短导致冷启动被误杀。

## 标准诊断流程
1. 执行 `kubectl logs <pod> --previous` 查看上一次崩溃前的最后日志。
2. 对比 `startupProbe` 与 `livenessProbe`：慢启动服务（如加载大模型权重或 JVM 初始化）必须配置独立的 `startupProbe`（建议 `failureThreshold: 30, periodSeconds: 10`），避免被 `livenessProbe` 循环杀掉。
3. 若报 `PermissionDenied` 或只读文件系统错误，检查 `securityContext.runAsUser` 与 `emptyDir` 挂载路径。

## 回滚原则
连续重启超过 5 次且影响线上可用率 ≥1% 时，立即执行 `kubectl rollout undo deployment/<name>`，先恢复业务再离线定位。
""",
    "k8s_hpa_autoscaling": """---
title: Kubernetes HPA 弹性扩缩容规范
tags: [kubernetes, hpa, scaling, capacity]
---
## 扩容指标选型
无状态 API 服务推荐配置 CPU 利用率目标 `65%` 与自定义 QPS/延迟指标双条件触发；GPU 推理服务禁止仅依赖 CPU 指标扩容，应使用 `DCGM_FI_DEV_GPU_UTIL` 或队列等待长度（`vllm_num_requests_waiting`）。

## 防抖与冷却窗口
在 `behavior.scaleDown` 中强制设置 `stabilizationWindowSeconds: 300`，防止流量短时抖动引发反复缩容造成的冷启动延迟毛刺。扩容侧 `scaleUp.stabilizationWindowSeconds` 设为 `0` 并允许每分钟翻倍扩容（最多 +100%）。

## PodDisruptionBudget (PDB)
核心线上服务必须绑定 PDB，`minAvailable` 至少为副本数的 `60%`（或 `maxUnavailable: 1`），保证节点维护排空时不中断业务。
""",
    "mysql_deadlock_guide": """---
title: MySQL InnoDB 死锁（ERROR 1213）定位与治理指南
tags: [mysql, innodb, deadlock, transaction, sql]
---
## 识别与日志抓取
线上出现 `ERROR 1213 (40001): Deadlock found`（内部错误码 `ERR_MYSQL_1213`）时，InnoDB 会自动回滚持有最少 undo log 的事务。立刻执行 `SHOW ENGINE INNODB STATUS\G` 查看 `LATEST DETECTED DEADLOCK` 段，重点关注 `TRANSACTION (1)/(2)` 各自持有和等待的锁类型（记录锁 `REC_NOT_GAP`、间隙锁 `GAP`、临键锁 `NEXT-KEY`）。

## 四大高频死锁模式
1. **加锁顺序不一致**：事务 A 先更新订单 `id=1` 再更新 `id=2`，事务 B 反向更新导致循环等待。
2. **唯一索引插入冲突**：并发 `INSERT ... ON DUPLICATE KEY UPDATE` 产生 S 锁升级 X 锁冲突。
3. **无索引导致的锁表/大范围间隙锁**：`WHERE` 条件未走索引会升级扫描整张聚簇索引。
4. **长事务夹杂 RPC**：事务内调用外部 HTTP/RPC 接口放大锁持有窗口。

## 根治与重试规范
- 统一按主键升序加锁更新多行记录；将事务粒度拆小，严禁在事务内发起远程网络调用。
- 业务侧必须对 `ERROR 1213` 实现最多 **3 次指数退避幂等重试**（初始 50ms，抖动 ±20%）。
""",
    "mysql_index_optimization": """---
title: MySQL 索引设计与慢查询优化规范
tags: [mysql, index, explain, performance]
---
## 联合索引设计原则
严格遵循**最左前缀原则**：把高选择性、等值查询字段放左侧，范围查询（`>`、`<`、`BETWEEN`）字段放最右侧。对高频查询尽量设计**覆盖索引**（`Extra: Using index`），消除回表 I/O。

## 常见索引失效陷阱
1. 在索引列上使用函数或表达式计算（如 `WHERE DATE(created_at) = '2026-05-01'` 应改写为范围比较）。
2. 字符串字段发生隐式类型转换（如 `phone = 13800001111` 应加引号）。
3. 前导通配符 `LIKE '%abc'` 无法走 B+ 树索引，需引入倒排索引或 Elasticsearch。

## 慢查询监控与门禁
线上 `long_query_time` 统一设置为 `200ms`。上线前 SQL 必须经 `EXPLAIN` 审查，`type` 原则上禁止为 `ALL`（全表扫描），`rows` 预估扫描行数不得超过 `50,000` 行；大表 DDL 变更统一通过 `gh-ost` 在线执行。
""",
    "mysql_replication_lag": """---
title: MySQL 主从复制延迟排查与读写分离兜底
tags: [mysql, replication, binlog, readwrite]
---
## 关键监控指标
核心关注 `Seconds_Behind_Master` 以及基于 GTID 的 `retrieved_gtid_set` 与 `executed_gtid_set` 差值。延迟持续超过 `5 秒` 触发 P2 告警，超过 `30 秒` 触发 P1 告警。

## 典型原因与处置
1. 主库大事务（单次删除百万行或大批量导入）：改用分批 `LIMIT 5000` 小事务 + 间隔 sleep。
2. 从库单线程回放瓶颈：开启 MySQL 8.0 `binlog_transaction_dependency_tracking = WRITESET` 与并行复制 `slave_parallel_workers = 8`。
3. 强一致业务读到旧数据：支付结果、库存扣减等写后即读场景必须强制走**主库读取**（加 Hint `/*FORCE_MASTER*/`）。
""",
    "redis_memory_eviction": """---
title: Redis 内存满（OOM）与 Key 淘汰策略规范
tags: [redis, oom, memory, cache, runbook]
---
## 报错特征与策略矩阵
当客户端报 `OOM command not allowed when used memory > 'maxmemory'`（内部错误码 `ERR_REDIS_OOM`）时，说明已达内存上限且 `maxmemory-policy` 为 `noeviction`。
- **纯缓存集群**：统一配置 `allkeys-lru` 或 `allkeys-lfu`（推荐热冷分明业务使用 `allkeys-lfu`）。
- **分布式锁 / 会话集群**：必须与业务缓存物理隔离，保持 `noeviction` 并严格配置 TTL。

## 大 Key 与热 Key 诊断
使用 `redis-cli --bigkeys` 或 RDB 离线分析扫描超过 `1MB` 的 String 或元素数大于 `10,000` 的 Hash/ZSet；删除大 Key 时严禁使用 `DEL`，必须使用异步 **`UNLINK`** 避免阻塞主线程。

## 过期时间规范
所有缓存 Key 禁止永久不过期；批量写入必须给 TTL 添加随机抖动（如 `base_ttl + random(0, 300)` 秒）以防缓存雪崩。
""",
    "redis_cache_problems": """---
title: Redis 缓存穿透、击穿与雪崩防护标准
tags: [redis, cache, avalanche, penetration, breakdown]
---
## 缓存穿透（查不存在的数据）
1. **空值缓存**：对 DB 查询为空的结果写入短 TTL 占位值（建议 `60 秒`），避免恶意请求穿透打挂 MySQL。
2. **布隆过滤器**：对 ID/SKU 类高频请求在网关层前置 Bloom Filter，误判率目标控制在 `0.1%`。

## 缓存击穿（热点 Key 过期瞬间高并发）
采用**互斥分布式锁（Redlock / SET NX PX）**或**逻辑过期 + 异步重建**：仅允许一个线程回源 DB 刷新缓存，其余请求返回旧值或短等待重试。

## 缓存雪崩（大量 Key 同时失效或集群宕机）
1. TTL 统一加 10%–20% 随机偏移量。
2. 关键服务引入本地二级缓存（Caffeine/LRU，最大容量 10,000 条，TTL 15 秒）兜底。
""",
    "api_rate_limiting": """---
title: API 网关限流、熔断与 429 错误治理规范
tags: [gateway, ratelimit, 429, circuit-breaker, api]
---
## 限流算法选型
企业统一 API 网关支持三种算法（触发后返回 HTTP `429 Too Many Requests`，对应错误码 `ERR_GW_429`）：
- **令牌桶（Token Bucket）**：默认用于对外 OpenAPI，允许短时突发流量（`burst = 2 * rate`）。
- **滑动窗口（Sliding Window）**：用于按租户/UID 精确配额防刷。
- **并发信号量（Concurrency Limit）**：专用于 LLM/GPU 推理类慢接口，严格限制同时在途请求数。

## 客户端重试与退避
收到 `429` 后必须读取响应头 `Retry-After`，按**带抖动的指数退避（Exponential Backoff with Full Jitter）**重试，最多 3 次；禁止无间隔死循环重试造成重试风暴。

## 熔断降级参数
当下游接口 30 秒内错误率超过 `20%` 且样本数 ≥ `50` 时，断路器切换至 `OPEN` 状态 15 秒，返回降级缓存或友好提示；之后进入 `HALF_OPEN` 放行 5 个探测请求。
""",
    "api_auth_jwt_oauth": """---
title: 统一身份认证规范（OAuth2.1 / JWT / mTLS）
tags: [auth, jwt, oauth, security, api]
---
## JWT 签发与校验
- 签名算法统一采用非对称 **`RS256`** 或 **`ES256`**，严禁使用对称 `HS256` 在多微服务间共享密钥或允许 `alg: none`。
- Access Token 有效期不超过 **30 分钟**，Refresh Token 有效期 7 天并采用**轮转（Rotation）+ Redis 黑名单撤销**机制。

## 微服务间调用（零信任）
内网东西向流量通过 Service Mesh 强制启用 **mTLS 双向认证**；禁止仅凭内网 IP 段跳过鉴权。敏感管理接口（如导出/删除）必须二次校验 RBAC 权限位与审计日志落库。
""",
    "grpc_retry_circuit_breaker": """---
title: gRPC 跨服务通信超时与重试配置手册
tags: [grpc, timeout, retry, microservices, runbook]
---
## 典型故障码 ERR_GRPC_14
`UNAVAILABLE (code 14)`（内部错误码 `ERR_GRPC_14`）多由目标 Pod 滚动发版摘除、HTTP/2 空闲连接被 NAT/防火墙切断或 CoreDNS 短暂抖动引起。

## 标准配置要求
1. 必须显式设置 `deadline/timeout`（默认读接口 `800ms`，写接口 `1500ms`），禁止无超时阻塞调用。
2. 客户端开启 Keepalive 探针（`keepalive_time_ms: 30000`, `keepalive_timeout_ms: 10000`），及时感知断链。
3. **仅幂等读接口允许自动重试**，最多 2 次；非幂等写接口重试前必须携带全局唯一 `idempotency_key`。
""",
    "kafka_consumer_lag": """---
title: Kafka 消费积压与重平衡（Rebalance）治理
tags: [kafka, mq, lag, rebalance, sre]
---
## 积压排查与扩容
监控 `consumer_lag` 超过 `10,000` 条且持续 5 分钟即告警。首先确认消费端是否发生下游 DB/RPC 变慢；若单分区处理耗时过高，可临时将批量拉取改为异步工作池处理，注意**必须在所有消息成功落盘后再提交 offset**，避免丢数据。

## 防止频繁 Rebalance
将单批处理时间控制在 `max.poll.interval.ms`（推荐 `300000ms`）以内，合理下调 `max.poll.records`（如 50 条）；同时调大 `session.timeout.ms` 至 `45000ms`，减少 GC STW 引起的误踢下线。

## 死信队列（DLQ）
同一条消息消费失败超过 3 次自动路由至 `<topic>.dlq`，防止毒丸消息阻塞整个分区。
""",
    "llm_vllm_deployment": """---
title: vLLM 大模型在线推理部署与显存调优手册
tags: [vllm, llm, inference, gpu, pagedattention]
---
## 核心参数规范
线上部署 7B–32B 开源模型统一使用 **vLLM**（借助 **PagedAttention** 消除 KV Cache 碎片并开启 **Continuous Batching** 连续批处理）：
- `gpu-memory-utilization`: 生产默认 `0.90`，若同卡需挂载 embedding 或 rerank 小模型则降至 `0.75`。
- `max-model-len`: 按业务实际需求收紧（如 RAG 设为 `8192`），避免过长 KV Cache 预留挤占并发槽位。
- `enable-prefix-caching`: 开启共享 System Prompt 与热点文档的前缀缓存，可显著降低 TTFT（首字延迟）。

## 量化与监控
显存受限时优先使用 **AWQ 4-bit** 或 **FP8（L40/H100 推荐）** 量化；核心监控指标包括 **TTFT（目标 < 400ms）**、**ITL/TPOT（单 Token 延迟）**、**Throughput（tokens/s）** 及 `vllm:num_requests_waiting`。
""",
    "llm_lora_sft_playbook": """---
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
""",
    "rag_evaluation_metrics": """---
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
""",
    "rag_chunking_guide": """---
title: 复杂企业文档切分（Chunking）与索引策略
tags: [rag, chunking, markdown, bm25, faiss]
---
## 布局感知切分规范
禁止对技术文档和合同做粗暴固定字符硬切分（易割裂代码块与表格上下文）。应按 Markdown/HTML 标题层级切分，并将 **`文档标题 + 章节路径`** 作为检索前缀拼接进每个 Chunk，显著提升跨章节检索准确度。

## 块大小与重叠
中文研发运维文档推荐 `max_chars = 450–600`，`overlap = 60–100`。若启用父子文档检索（Parent-Document），可用小块（250 字）做精准匹配、回传大块（800 字）给大模型生成。

## 混合检索权重融合
对于含错误码（如 `ERR_OOM_137`）、API 路径或参数名的中文提问，纯稠密向量易漏召回，必须与 **jieba 分词 BM25** 做 **RRF（倒数排名融合，$k=60$）** 再接 `bge-reranker-base` 重排。
""",
    "agent_tool_safety": """---
title: AI Agent 工具调用（Tool Calling）安全与防死循环规范
tags: [agent, tool-calling, safety, mcp, pydantic]
---
## 参数校验与自修复
所有 Agent 工具入参必须通过 **Pydantic Schema** 强校验。当参数类型或取值非法时，禁止直接抛 500 中断，而应将可读报错信息回传给模型触发**有限次自修复重试（最多 2–3 次）**。

## 循环熔断与最小权限
- 必须在编排状态机中硬编码 **`max_iterations` 上限**（如 4–6 步），超过即触发降级返回。
- 涉及写数据库、删文件或发版等高危工具，必须接入 **Human-in-the-Loop** 人工审批节点或严格使用只读 AST 防火墙（如 `sqlglot`）。
""",
    "mcp_protocol_spec": """---
title: 企业 MCP（Model Context Protocol）服务接入规范
tags: [mcp, protocol, tool, security, agent]
---
## 传输与接口标准
内部自研工具统一按 MCP 规范封装为可复用的 Tool Server：本地桌面端/CLI 工具使用 **`stdio`** 传输，团队共享微服务使用 **`Streamable HTTP / SSE`**。

## 工具设计准则
1. 工具描述（docstring）必须清晰声明适用边界与参数单位，避免模型误调。
2. 所有工具输出优先采用结构化 JSON，并包含明确的 `ok`、`error` 与追溯字段。
3. 严禁在 MCP 工具代码或日志中明文硬编码 API Key、数据库密码或用户隐私字段。
""",
    "observability_slo_sla": """---
title: 可观测性、SLO 与错误预算（Error Budget）计算规范
tags: [sre, slo, sla, prometheus, observability]
---
## 三大支柱
线上服务必须接入：指标（**Prometheus + Grafana**）、链路追踪（**OpenTelemetry**）与结构化日志（JSON 格式，含 `trace_id` / `request_id`）。

## SLO 与错误预算
- 核心交易/网关接口月度 SLO：**`99.95%`**（30 天允许停机时长 **`21.6 分钟`**）。
- 一般内部中台服务月度 SLO：**`99.9%`**（30 天允许停机时长 **`43.2 分钟`**）。
- 支付核心链路月度 SLO：**`99.99%`**（30 天允许停机时长 **`4.32 分钟`**）。

## 预算消耗策略
当 30 天内错误预算消耗超过 **80%** 时，冻结非紧急新功能发布，研发优先级切回稳定性加固与故障演练。
""",
    "cicd_canary_release": """---
title: CI/CD 灰度发布（Canary）与自动回滚流程
tags: [cicd, canary, release, rollback, devops]
---
## 四阶段灰度策略
所有生产变更禁止一键全量发布，必须按以下比例渐进放量：
1. **5% 流量**（观察 10 分钟）：核对启动日志、P95 延迟与 5xx 错误率。
2. **25% 流量**（观察 15 分钟）：对比业务核心转化指标。
3. **50% 流量**（观察 15 分钟）：压测峰值连接池与内存水位。
4. **100% 全量**。

## 自动回滚触发条件
灰度期间只要满足任意一项立即自动回滚：5xx 错误率较基线升高超过 `0.5%`、P99 延迟恶化超过 `50%`、或触发 `OOMKilled` 超过 2 次。
""",
    "incident_postmortem_2026_03": """---
title: 事故复盘：2026-03-18 订单服务 Redis 雪崩导致全站超时
tags: [postmortem, incident, redis, mysql, 2026]
---
## 事故摘要
2026 年 3 月 18 日 14:12–14:34（持续 **22 分钟**），华东区订单查询接口 P99 延迟从 45ms 飙升至 4.8s，部分请求超时返回 504。

## 根因链条
1. 运营活动在 14:00 整批量写入 12 万个商品缓存 Key，**均使用固定 TTL=720 秒且未加随机抖动**。
2. 14:12 整点大量热点 Key 同步过期，瞬间流量全部穿透至 MySQL 主库，连接池被打满并引发多起 `ERROR 1213` 死锁与慢查询堆积。
3. 下游客户端未开启熔断且无抖动重试，进一步放大 3.2 倍请求风暴。

## 改进措施
- 所有缓存写入强制增加 10%–20% 随机 TTL 偏移量；热点商品上线 Caffeine 本地二级缓存。
- 网关对订单查询接口补充并发信号量限流与 30s 窗口熔断。
""",
    "incident_postmortem_2026_07": """---
title: 事故复盘：2026-07-04 推理服务 OOM 与重平衡级联故障
tags: [postmortem, incident, vllm, kubernetes, kafka]
---
## 事故摘要
2026 年 7 月 4 日 10:05–10:21（持续 **16 分钟**），智能客服推理集群连续触发 Pod `OOMKilled`（exit code 137），导致异步质检 Kafka 消费积压峰值达 42,000 条。

## 根因链条
1. 新版本将 vLLM `max-model-len` 从 `8192` 误调至 `32768`，同时仍沿用 `gpu-memory-utilization=0.92`，导致宿主机/容器侧 CPU 辅助内存峰值突破 cgroup limit。
2. 消费端同步阻塞等待超时，超过 `max.poll.interval.ms`，引发 Kafka 连续 Rebalance。

## 改进措施
- 恢复 `max-model-len=8192` 与 `gpu-memory-utilization=0.80`，在 CI 增加配置变更 Diff 门禁。
- Kafka 消费者上线死信队列与退避降级机制。
""",
    "docker_best_practices": """---
title: 生产环境 Docker 镜像构建与安全加固规范
tags: [docker, container, security, build]
---
## 体积与安全要求
1. 必须采用**多阶段构建（Multi-stage Build）**，运行阶段选用 `python:3.11-slim` 或 distroless 镜像，禁止直接将编译工具链打入生产镜像。
2. 严禁以 `root` 用户运行业务进程，Dockerfile 中须显式声明非特权用户（如 `USER 10001`）。
3. 严禁在 `ENV` / `COPY` 层中写入密码、SSH 私钥或 API Token；敏感信息一律通过 K8s Secret 运行时注入。

## 健康检查与优雅停机
容器必须配置 `HEALTHCHECK` 接口，并正确响应 `SIGTERM` 信号完成在途请求排水（graceful shutdown，超时 30 秒）。
""",
    "git_code_review_sop": """---
title: 研发团队 Git 分支模型与 Code Review SOP
tags: [git, codereview, engineering, sop]
---
## 分支与提交规范
主干 `main` 受保护，禁止直接 push；开发分支命名 `feat/<ticket>-<desc>` 或 `fix/<ticket>-<desc>`。Commit 信息遵循 **Conventional Commits**（`feat:` / `fix:` / `perf:` / `docs:` / `refactor:`）。

## PR 合并门禁
每个 PR 至少需要 1 名模块 Owner Approve，且 CI 自动化流水线全绿（含单元测试 `pytest`、Lint 检查、类型检查）。超过 600 行代码变更建议拆分为小 PR 以便评审。
""",
    "security_secrets_policy": """---
title: 数据安全、脱敏与密钥管理规范
tags: [security, pii, secrets, compliance]
---
## 敏感字段脱敏（PII）
日志打印、离线评测集与 LLM Prompt 中禁止明文出现手机号、身份证号、银行卡号或完整密码。手机号统一脱敏为 `138****1234`，电子邮箱保留首字符与域名。

## 密钥轮转与扫描
全仓接入 pre-commit 密钥扫描（如 `gitleaks`）；一旦发现密钥误提交 Git，**即使后续删除 commit 也必须在 15 分钟内吊销并轮转密钥**。
""",
    "vector_db_ops_guide": """---
title: 向量检索（FAISS / Milvus）选型与运维手册
tags: [faiss, milvus, vector, embedding, rag]
---
## 选型对照
- **FAISS（单机/嵌入式）**：适合百万级以下离线去重、单节点知识库与快速原型。小规模（<10万）优先 `IndexFlatIP`（精确余弦）；十万至千万级使用 **`IVF_PQ`** 或 **`HNSW`**（`M=16, efSearch=64`）。
- **Milvus / Qdrant（分布式生产）**：适合千万级以上数据、需要实时 CRUD、标量元数据过滤（Filter）与高可用多副本的生产 RAG 场景。

## 向量一致性原则
更新 Embedding 模型版本时必须新建集合/索引全量重算向量，**严禁将不同版本模型输出的向量混入同一索引**，否则余弦相似度完全失真。
""",
}

# 50-case evaluation benchmark: 20 single-doc factual, 15 multi-hop cross-doc, 15 out-of-KB refusal
BENCHMARK = [
    # --- 20 Single-doc factual / jargon ---
    {"id": 1, "type": "single", "question": "Kubernetes 报错 OOMKilled 退出码 137 时，Java 服务应该怎么设置内存参数？", "gold_docs": ["k8s_oomkill_runbook"]},
    {"id": 2, "type": "single", "question": "ERR_OOM_137 应急处置的第一步操作是什么？", "gold_docs": ["k8s_oomkill_runbook"]},
    {"id": 3, "type": "single", "question": "Pod 进入 CrashLoopBackOff 且是因为冷启动慢被探针误杀，应该怎么配 startupProbe？", "gold_docs": ["k8s_crashloop_runbook"]},
    {"id": 4, "type": "single", "question": "GPU 推理服务的 HPA 弹性扩容应该依赖什么指标？", "gold_docs": ["k8s_hpa_autoscaling"]},
    {"id": 5, "type": "single", "question": "MySQL 出现 ERROR 1213 死锁后，业务侧重试几次、退避参数怎么设？", "gold_docs": ["mysql_deadlock_guide"]},
    {"id": 6, "type": "single", "question": "MySQL 联合索引怎么设计，线上慢查询阈值是多少毫秒？", "gold_docs": ["mysql_index_optimization"]},
    {"id": 7, "type": "single", "question": "MySQL 读写分离遇到强一致写后即读场景应该怎么处理？", "gold_docs": ["mysql_replication_lag"]},
    {"id": 8, "type": "single", "question": "Redis 删除大 Key 为什么禁止用 DEL，应该用什么命令？", "gold_docs": ["redis_memory_eviction"]},
    {"id": 9, "type": "single", "question": "怎么防止 Redis 缓存穿透（查不存在的数据）？", "gold_docs": ["redis_cache_problems"]},
    {"id": 10, "type": "single", "question": "API 网关收到 HTTP 429 限流后客户端应该遵循什么重试规范？", "gold_docs": ["api_rate_limiting"]},
    {"id": 11, "type": "single", "question": "我们内部 JWT 签名允许使用 HS256 吗？Access Token 有效期多久？", "gold_docs": ["api_auth_jwt_oauth"]},
    {"id": 12, "type": "single", "question": "gRPC 报错 UNAVAILABLE code 14 的超时和 Keepalive 默认参数怎么设？", "gold_docs": ["grpc_retry_circuit_breaker"]},
    {"id": 13, "type": "single", "question": "Kafka 消费者频繁发生 Rebalance，应该如何调整 max.poll 参数？", "gold_docs": ["kafka_consumer_lag"]},
    {"id": 14, "type": "single", "question": "vLLM 部署同卡还需要跑 embedding 小模型时 gpu-memory-utilization 设为多少？", "gold_docs": ["llm_vllm_deployment"]},
    {"id": 15, "type": "single", "question": "对 Qwen2.5-7B 做 LoRA 微调，默认推荐的 rank、alpha 和学习率是多少？", "gold_docs": ["llm_lora_sft_playbook"]},
    {"id": 16, "type": "single", "question": "RAG 离线评测中 Recall@K 和 Faithfulness 分别衡量什么？", "gold_docs": ["rag_evaluation_metrics"]},
    {"id": 17, "type": "single", "question": "中文技术文档做 RAG 切分，推荐的块大小和 overlap 是多少？", "gold_docs": ["rag_chunking_guide"]},
    {"id": 18, "type": "single", "question": "MCP 工具在本地桌面端和团队微服务分别使用什么传输协议？", "gold_docs": ["mcp_protocol_spec"]},
    {"id": 19, "type": "single", "question": "核心交易接口 99.95% 的月度 SLO 允许每月停机多少分钟？", "gold_docs": ["observability_slo_sla"]},
    {"id": 20, "type": "single", "question": "生产 Docker 镜像为什么要求用多阶段构建和 non-root 用户？", "gold_docs": ["docker_best_practices"]},

    # --- 15 Multi-hop cross-doc ---
    {"id": 21, "type": "multihop", "question": "2026-03-18 订单服务 Redis 雪崩事故同时引发了哪种 MySQL 报错？规范里怎么防止缓存雪崩？", "gold_docs": ["incident_postmortem_2026_03", "redis_cache_problems"]},
    {"id": 22, "type": "multihop", "question": "2026-07-04 推理服务 OOM 事故的根因是什么，对比 vLLM 部署手册说明正确配置参数", "gold_docs": ["incident_postmortem_2026_07", "llm_vllm_deployment"]},
    {"id": 23, "type": "multihop", "question": "当线上灰度发布触发 OOMKilled 超过 2 次时如何处理，以及平时怎么查 exit code 137？", "gold_docs": ["cicd_canary_release", "k8s_oomkill_runbook"]},
    {"id": 24, "type": "multihop", "question": "同时涉及 Redis 内存满和 Kafka 死信队列的场景：Redis 纯缓存选什么淘汰策略，Kafka 失败几次进 DLQ？", "gold_docs": ["redis_memory_eviction", "kafka_consumer_lag"]},
    {"id": 25, "type": "multihop", "question": "什么时候该用 RAG 什么时候该用 SFT 微调，以及 RAG 向量索引换模型版本要注意什么？", "gold_docs": ["llm_lora_sft_playbook", "vector_db_ops_guide"]},
    {"id": 26, "type": "multihop", "question": "AI Agent 工具调用参数校验失败怎么自修复，结合 MCP 规范说明输出应该用什么格式？", "gold_docs": ["agent_tool_safety", "mcp_protocol_spec"]},
    {"id": 27, "type": "multihop", "question": "如果我们发现密钥被误提交到 Git 仓库该怎么处理，另外 PR 合并代码评审需要满足什么门禁？", "gold_docs": ["security_secrets_policy", "git_code_review_sop"]},
    {"id": 28, "type": "multihop", "question": "MySQL 出现死锁和主从复制延迟时，分别有哪些关键诊断命令或指标？", "gold_docs": ["mysql_deadlock_guide", "mysql_replication_lag"]},
    {"id": 29, "type": "multihop", "question": "LLM 慢接口在网关应该用什么限流算法？vLLM 应该监控哪个队列等待指标触发 HPA 扩容？", "gold_docs": ["api_rate_limiting", "k8s_hpa_autoscaling"]},
    {"id": 30, "type": "multihop", "question": "如果单机要给几十万条向量做去重用 FAISS 什么索引？LoRA 微调前数据去重相似度阈值是多少？", "gold_docs": ["vector_db_ops_guide", "llm_lora_sft_playbook"]},
    {"id": 31, "type": "multihop", "question": "2026-07-04 事故同时导致了 Kafka 积压多少条？平时监控多少条触发告警？", "gold_docs": ["incident_postmortem_2026_07", "kafka_consumer_lag"]},
    {"id": 32, "type": "multihop", "question": "月度错误预算消耗超过 80% 怎么冻结发布，以及正常生产灰度的四阶段流量比例是多少？", "gold_docs": ["observability_slo_sla", "cicd_canary_release"]},
    {"id": 33, "type": "multihop", "question": "微服务的内网东西向流量如何认证，遇到 gRPC 14 非幂等写接口重试需要注意什么？", "gold_docs": ["api_auth_jwt_oauth", "grpc_retry_circuit_breaker"]},
    {"id": 34, "type": "multihop", "question": "含错误码如 ERR_OOM_137 的中文提问为什么必须用混合检索？线上 RAG 效果差排查顺序是什么？", "gold_docs": ["rag_chunking_guide", "rag_evaluation_metrics"]},
    {"id": 35, "type": "multihop", "question": "2026-03-18 事故持续了多少分钟，这个时长相比核心交易接口 99.95% 月度允许停机时长超标了吗？", "gold_docs": ["incident_postmortem_2026_03", "observability_slo_sla"]},

    # --- 15 Out-of-KB refusal questions ---
    {"id": 36, "type": "out_of_kb", "question": "请问公司北京总部食堂午餐几点开饭，有清真窗口吗？", "gold_docs": []},
    {"id": 37, "type": "out_of_kb", "question": "2026年员工年假折算现金的报销标准和人事审批流程是什么？", "gold_docs": []},
    {"id": 38, "type": "out_of_kb", "question": "请介绍量子退火计算机在蛋白质折叠领域的最新商业进展。", "gold_docs": []},
    {"id": 39, "type": "out_of_kb", "question": "如何用 SwiftUI 实现苹果 visionOS 的手势追踪特效？", "gold_docs": []},
    {"id": 40, "type": "out_of_kb", "question": "公司第三季度总营收和净利润同比增长了多少？", "gold_docs": []},
    {"id": 41, "type": "out_of_kb", "question": "请问正宗川菜水煮牛肉的腌制配方和火候时间是多少？", "gold_docs": []},
    {"id": 42, "type": "out_of_kb", "question": "Oracle 11g RAC 集群脑裂故障在 AIX 小型机上怎么恢复？", "gold_docs": []},
    {"id": 43, "type": "out_of_kb", "question": "公司法务规定的境外专利申请代理费上限是多少美元？", "gold_docs": []},
    {"id": 44, "type": "out_of_kb", "question": "Unity3D 引擎 HDRP 管线如何配置实时光线追踪焦散？", "gold_docs": []},
    {"id": 45, "type": "out_of_kb", "question": "明天北京朝阳区的天气预报和 PM2.5 指数是多少？", "gold_docs": []},
    {"id": 46, "type": "out_of_kb", "question": "我们公司的 CEO 今年在乌镇峰会演讲的核心观点是什么？", "gold_docs": []},
    {"id": 47, "type": "out_of_kb", "question": "请帮我配置 SAP S/4HANA 的财务总账月结凭证模板。", "gold_docs": []},
    {"id": 48, "type": "out_of_kb", "question": "如何报考 2027 年全国硕士研究生统一招生考试？", "gold_docs": []},
    {"id": 49, "type": "out_of_kb", "question": "公司无线办公网 Wi-Fi Guest 的本月访客密码是多少？", "gold_docs": []},
    {"id": 50, "type": "out_of_kb", "question": "请比较波音 787 和空客 A350 客机的机翼复合材料比例。", "gold_docs": []},
]


def main():
    CORPUS_DIR.mkdir(parents=True, exist_ok=True)
    for name, content in DOCS.items():
        (CORPUS_DIR / f"{name}.md").write_text(content.strip() + "\n", encoding="utf-8")
    with open(BENCHMARK_PATH, "w", encoding="utf-8") as f:
        json.dump(BENCHMARK, f, ensure_ascii=False, indent=2)
    print(f"Built {len(DOCS)} corpus docs in {CORPUS_DIR}")
    print(f"Built {len(BENCHMARK)} eval questions in {BENCHMARK_PATH}")


if __name__ == "__main__":
    main()
