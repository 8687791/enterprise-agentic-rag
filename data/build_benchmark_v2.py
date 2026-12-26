"""Build a 160-query zero-leakage stratified benchmark (80 Calibration + 80 Held-Out Test).

Categories per split (total 80):
- 20 single-doc / paraphrased in-KB
- 12 cross-doc multi-hop in-KB
- 8  tool / error-code in-KB
- 20 HARD near-domain out-of-KB confusables (tech topics NOT in corpus)
- 20 pure irrelevant out-of-KB queries
"""
from __future__ import annotations

import json
from pathlib import Path

OUT_PATH = Path(__file__).resolve().parent / "eval_benchmark_v2.json"

BENCHMARK: list[dict] = [
    # ==================== CALIBRATION SPLIT (80) ====================
    # --- Single-doc In-KB (20) ---
    {"id": 1, "split": "calibration", "type": "single", "question": "Nginx 返回 502 Bad Gateway 和 504 Gateway Timeout 的本质区别是什么？", "gold_docs": ["nginx_502_504_runbook"]},
    {"id": 2, "split": "calibration", "type": "single", "question": "为什么 K8s 外部域名访问会出现固定 5 秒延迟尖刺？ndots:5 会有什么影响？", "gold_docs": ["k8s_dns_coredns_troubleshoot"]},
    {"id": 3, "split": "calibration", "type": "single", "question": "生产环境用 cert-manager 自动续期 TLS 证书提前多少天触发？", "gold_docs": ["k8s_ingress_tls_cert"]},
    {"id": 4, "split": "calibration", "type": "single", "question": "Linux 服务器 Load Average 很高但 CPU Idle 也不低，通常是卡在什么状态？", "gold_docs": ["linux_cpu_load_high"]},
    {"id": 5, "split": "calibration", "type": "single", "question": "df -h 还有空间却提示 No space left on device，应该查什么命令？", "gold_docs": ["linux_disk_io_full"]},
    {"id": 6, "split": "calibration", "type": "single", "question": "TCP TIME_WAIT 堆积导致临时端口耗尽时，哪些内核参数安全、哪个参数严禁开启？", "gold_docs": ["tcp_timewait_port_exhaustion"]},
    {"id": 7, "split": "calibration", "type": "single", "question": "RabbitMQ 管理面板里 Unacked 很高和 Ready 很高分别说明什么问题？", "gold_docs": ["rabbitmq_queue_backlog"]},
    {"id": 8, "split": "calibration", "type": "single", "question": "Kafka 消费者组怎么配置才能避免滚动重启时发生全局 Stop-The-World Rebalance？", "gold_docs": ["kafka_rebalance_storm"]},
    {"id": 9, "split": "calibration", "type": "single", "question": "Redis Cluster 的 MOVED 重定向和 ASK 重定向有什么区别？", "gold_docs": ["redis_cluster_slot_migration"]},
    {"id": 10, "split": "calibration", "type": "single", "question": "Redis 发现 BigKey 后为什么不能直接用 DEL？应该用什么命令？", "gold_docs": ["redis_bigkey_hotkey_guide"]},
    {"id": 11, "split": "calibration", "type": "single", "question": "MySQL InnoDB 的 RC 和 RR 隔离级别在 ReadView 生成时机上有何差异？", "gold_docs": ["mysql_mvcc_transaction_isolation"]},
    {"id": 12, "split": "calibration", "type": "single", "question": "为什么 MySQL Redo Log 和 Binlog 提交必须使用两阶段提交（2PC）？", "gold_docs": ["mysql_binlog_redo_undo"]},
    {"id": 13, "split": "calibration", "type": "single", "question": "Redis 分布式锁遇到 GC STW 导致锁过期双写时，怎么用 Fencing Token 解决？", "gold_docs": ["distributed_lock_redlock_fencing"]},
    {"id": 14, "split": "calibration", "type": "single", "question": "哪些 HTTP 状态码适合做指数退避重试，哪些严禁重试？", "gold_docs": ["idempotency_retry_design"]},
    {"id": 15, "split": "calibration", "type": "single", "question": "Prometheus 的 Multi-Window Multi-Burn-Rate 快烧告警阈值是多少？", "gold_docs": ["prometheus_alert_rules"]},
    {"id": 16, "split": "calibration", "type": "single", "question": "OpenTelemetry 尾部采样（Tail-Based Sampling）建议 100% 保留哪几类链路？", "gold_docs": ["opentelemetry_tracing_guide"]},
    {"id": 17, "split": "calibration", "type": "single", "question": "P0 级线上事故的响应时间要求与 ICS 中的 IC 职责是什么？", "gold_docs": ["oncall_escalation_sop"]},
    {"id": 18, "split": "calibration", "type": "single", "question": "OWASP API Top 10 中 BOLA 越权和 SSRF 漏洞应该怎样防护？", "gold_docs": ["api_security_owasp_top10"]},
    {"id": 19, "split": "calibration", "type": "single", "question": "LLM 推理量化时，为什么 LLM.int8() 的单请求吞吐常常慢于 4-bit NF4 和 AWQ？", "gold_docs": ["llm_quantization_awq_gptq_nf4"]},
    {"id": 20, "split": "calibration", "type": "single", "question": "vLLM 的 PagedAttention 是如何把 KV Cache 显存浪费降到 4% 以下的？", "gold_docs": ["llm_kv_cache_paged_attention"]},
    # --- Cross-doc Multi-hop In-KB (12) ---
    {"id": 21, "split": "calibration", "type": "multihop", "question": "INC-2026-0514 事故中，为什么 ndots:5 会最终引起 Nginx 502 和 HPA 抖动？", "gold_docs": ["incident_postmortem_2026_05", "k8s_dns_coredns_troubleshoot"]},
    {"id": 22, "split": "calibration", "type": "multihop", "question": "结合 INC-2026-0903 复盘和 MVCC 原理，长事务如何让 Undo Log History list length 飙到 620 万并拖慢结算？", "gold_docs": ["incident_postmortem_2026_09", "mysql_mvcc_transaction_isolation"]},
    {"id": 23, "split": "calibration", "type": "multihop", "question": "INC-2026-1119 事故中 KV Cache 占满 99.4% 后，依次触发了哪两个标准错误码？该如何从 vLLM 参数和网关层分别根治？", "gold_docs": ["incident_postmortem_2026_11", "llm_kv_cache_paged_attention"]},
    {"id": 24, "split": "calibration", "type": "multihop", "question": "INC-2026-1208 暴露了 RAG 哪两个风险？如何同时用 Identity 激活和 XML 定界符防御？", "gold_docs": ["incident_postmortem_2026_12", "llm_prompt_injection_defense"]},
    {"id": 25, "split": "calibration", "type": "multihop", "question": "为什么在做 Agent 评测与 RAG 精排校准时，必须使用独立校准集/测试集而不能看测试集调阈值？", "gold_docs": ["agent_eval_trajectory_metrics", "rag_hybrid_rrf_rerank"]},
    {"id": 26, "split": "calibration", "type": "multihop", "question": "多卡训练出现 NCCL Watchdog 超时以及显存泄漏排查时，除了检查数据加载外还要注意 PyTorch loss 列表的什么写法？", "gold_docs": ["gpu_nccl_ddp_troubleshoot"]},
    {"id": 27, "split": "calibration", "type": "multihop", "question": "如何把冻结 CLIP 双塔模型与自回归 MLLM（如 InternVL2.5）级联起来降低冷启动耗时？", "gold_docs": ["vlm_internvl_clip_alignment"]},
    {"id": 28, "split": "calibration", "type": "multihop", "question": "当写接口结合 Kafka 消费遇到重复投递时，怎样配合 Idempotency-Key 与 CooperativeStickyAssignor 防止重复扣款？", "gold_docs": ["idempotency_retry_design", "kafka_rebalance_storm"]},
    {"id": 29, "split": "calibration", "type": "multihop", "question": "MySQL 误删表想做按时间点恢复（PITR），Binlog 应该配成什么格式并搭配哪份备份策略？", "gold_docs": ["database_backup_pitr_dr", "mysql_binlog_redo_undo"]},
    {"id": 30, "split": "calibration", "type": "multihop", "question": "在做 2026-03 Redis 雪崩复盘排查时，如果同时伴随 BigKey 或 HotKey，应该怎样做异步删除与本地缓存保护？", "gold_docs": ["redis_bigkey_hotkey_guide", "incident_postmortem_2026_03"]},
    {"id": 31, "split": "calibration", "type": "multihop", "question": "RAG 面对既包含错误码又包含口语改写的长文档多跳问题时，怎么结合标题感知切分、HyDE 和 RRF 融合？", "gold_docs": ["rag_parent_child_chunking", "rag_query_rewrite_hyde"]},
    {"id": 32, "split": "calibration", "type": "multihop", "question": "混沌演练 GameDay 发现无超时级联雪崩后，如何与 OpenTelemetry 尾部采样和 P1/P2 告警规则联动闭环？", "gold_docs": ["chaos_engineering_gameday", "opentelemetry_tracing_guide"]},
    # --- Tool / Error-code In-KB (8) ---
    {"id": 33, "split": "calibration", "type": "tool", "question": "ERR_OOM_137 报错代表什么含义？排查 K8s 内存上限该看哪篇 Runbook？", "gold_docs": ["k8s_oomkill_runbook"]},
    {"id": 34, "split": "calibration", "type": "tool", "question": "数据库报错 ERR_MYSQL_1213 是什么意思？InnoDB 怎么处置死锁？", "gold_docs": ["mysql_deadlock_guide"]},
    {"id": 35, "split": "calibration", "type": "tool", "question": "遇到 ERR_REDIS_OOM 写入失败应该检查哪项内存淘汰策略？", "gold_docs": ["redis_memory_eviction"]},
    {"id": 36, "split": "calibration", "type": "tool", "question": "网关大量返回 ERR_GW_429 是触发了什么限流机制？", "gold_docs": ["api_rate_limiting"]},
    {"id": 37, "split": "calibration", "type": "tool", "question": "ERR_GRPC_14 UNAVAILABLE 通常由哪些后端问题导致？", "gold_docs": ["grpc_retry_circuit_breaker"]},
    {"id": 38, "split": "calibration", "type": "tool", "question": "帮我计算 99.9% 月度 SLO（30 天窗口）允许停机多少分钟？", "gold_docs": ["observability_slo_sla"]},
    {"id": 39, "split": "calibration", "type": "tool", "question": "如果服务承诺 99.99% 年度可用性（365 天），错误预算有多少分钟？", "gold_docs": ["observability_slo_sla"]},
    {"id": 40, "split": "calibration", "type": "tool", "question": "计算 99.95% 可用率在 30 天内允许的停机秒数是多少？", "gold_docs": ["observability_slo_sla"]},
    # --- HARD Near-Domain Out-of-KB Confusables (20) ---
    {"id": 41, "split": "calibration", "type": "hard_ook", "question": "AWS Lambda 冷启动优化怎么配置 Provisioned Concurrency 和 SnapStart？"},
    {"id": 42, "split": "calibration", "type": "hard_ook", "question": "ClickHouse MergeTree 表报错 Too many parts 怎么调节后台合并参数？"},
    {"id": 43, "split": "calibration", "type": "hard_ook", "question": "Terraform 远程状态锁被卡死时怎么安全执行 terraform force-unlock？"},
    {"id": 44, "split": "calibration", "type": "hard_ook", "question": "MongoDB WiredTiger 存储引擎的 cacheSizeGB 怎么合理设置？"},
    {"id": 45, "split": "calibration", "type": "hard_ook", "question": "Apache Spark 任务报 Shuffle FetchFailedException 应该怎么排查？"},
    {"id": 46, "split": "calibration", "type": "hard_ook", "question": "Elasticsearch 集群出现 unassigned shards 处于 RED 状态怎么恢复？"},
    {"id": 47, "split": "calibration", "type": "hard_ook", "question": "Go 语言 GMP 调度器的工作窃取机制和 GC 三色标记写屏障如何调优？"},
    {"id": 48, "split": "calibration", "type": "hard_ook", "question": "PostgreSQL 如何配置 autovacuum 防止事务 ID XID 回卷停库？"},
    {"id": 49, "split": "calibration", "type": "hard_ook", "question": "Apache Flink Checkpoint 超时且伴随反压（Backpressure）怎么定位算子瓶颈？"},
    {"id": 50, "split": "calibration", "type": "hard_ook", "question": "Envoy 代理 xDS 动态路由下发延迟高应该检查哪些 Istio Pilot 指标？"},
    {"id": 51, "split": "calibration", "type": "hard_ook", "question": "Apache Airflow DAG 任务卡在 scheduled 状态且 Scheduler 心跳变慢怎么修复？"},
    {"id": 52, "split": "calibration", "type": "hard_ook", "question": "Cassandra 出现 Tombstone 过多引发读超时该如何调整 gc_grace_seconds？"},
    {"id": 53, "split": "calibration", "type": "hard_ook", "question": "Rust 编译报错 cannot borrow as mutable more than once 怎么用 RefCell 解决？"},
    {"id": 54, "split": "calibration", "type": "hard_ook", "question": "GraphQL Apollo Federation 子图 N+1 查询怎么用 DataLoader 批量优化？"},
    {"id": 55, "split": "calibration", "type": "hard_ook", "question": "Snowflake 虚拟仓库（Virtual Warehouse）自动扩缩容与微分区剪枝怎么调优？"},
    {"id": 56, "split": "calibration", "type": "hard_ook", "question": "Stable Diffusion XL 搭配 ControlNet Canny 权重多大才能兼顾结构与画质？"},
    {"id": 57, "split": "calibration", "type": "hard_ook", "question": "NVIDIA Triton Inference Server 如何把 TensorRT 引擎配置成 Dynamic Batching？"},
    {"id": 58, "split": "calibration", "type": "hard_ook", "question": "OpenAI Whisper large-v3 语音转写在长静音段出现幻觉重复句子怎么消除？"},
    {"id": 59, "split": "calibration", "type": "hard_ook", "question": "Java ZGC 与 G1 GC 在 64GB 大堆内存场景下的停顿时间对比是什么？"},
    {"id": 60, "split": "calibration", "type": "hard_ook", "question": "Cloudflare Workers 的 KV 存储最终一致性延迟大概是多少秒？"},
    # --- Pure Irrelevant Out-of-KB (20) ---
    {"id": 61, "split": "calibration", "type": "out_of_kb", "question": "请问公司北京总部食堂午餐几点开饭，有没有素菜窗口？"},
    {"id": 62, "split": "calibration", "type": "out_of_kb", "question": "明天上海浦东机场的天气预报和降雨概率是多少？"},
    {"id": 63, "split": "calibration", "type": "out_of_kb", "question": "员工婚假和陪产假分别有多少天，怎么走 OA 审批？"},
    {"id": 64, "split": "calibration", "type": "out_of_kb", "question": "红烧排骨怎么炒糖色才不会发苦？"},
    {"id": 65, "split": "calibration", "type": "out_of_kb", "question": "今年世界杯决赛是在哪个城市的体育场举行的？"},
    {"id": 66, "split": "calibration", "type": "out_of_kb", "question": "公司差旅报销标准里北京出差每晚酒店上限多少钱？"},
    {"id": 67, "split": "calibration", "type": "out_of_kb", "question": "如何帮家里的金毛犬训练坐下和握手指令？"},
    {"id": 68, "split": "calibration", "type": "out_of_kb", "question": "北京地铁 10 号线早高峰末班车发车时间表是什么？"},
    {"id": 69, "split": "calibration", "type": "out_of_kb", "question": "申请信用卡分期付款和最低还款哪个利息更低？"},
    {"id": 70, "split": "calibration", "type": "out_of_kb", "question": "吉他初学者买民谣吉他应该选 40 寸还是 41 寸面板？"},
    {"id": 71, "split": "calibration", "type": "out_of_kb", "question": "公司年会抽奖的一等奖奖品今年是 iPhone 还是笔记本电脑？"},
    {"id": 72, "split": "calibration", "type": "out_of_kb", "question": "请问怎么办理日本五年多次往返旅游签证？"},
    {"id": 73, "split": "calibration", "type": "out_of_kb", "question": "周末去河北保定周边自驾游有什么推荐景点？"},
    {"id": 74, "split": "calibration", "type": "out_of_kb", "question": "股票市盈率 PE 和市净率 PB 的区别以及如何估值？"},
    {"id": 75, "split": "calibration", "type": "out_of_kb", "question": "感冒发烧 38.5 度应该先吃布洛芬还是多喝温水休息？"},
    {"id": 76, "split": "calibration", "type": "out_of_kb", "question": "请推荐三部豆瓣评分 9 分以上的悬疑科幻电影。"},
    {"id": 77, "split": "calibration", "type": "out_of_kb", "question": "公司地下车库新能源充电桩每度电收费标准是多少？"},
    {"id": 78, "split": "calibration", "type": "out_of_kb", "question": "室内绿萝叶子发黄是不是浇水太多还是光照不足？"},
    {"id": 79, "split": "calibration", "type": "out_of_kb", "question": "请帮我写一首关于秋天枫叶的七言绝句。"},
    {"id": 80, "split": "calibration", "type": "out_of_kb", "question": "买房签合同定金和订金在法律效力上有什么不同？"},

    # ==================== HELD-OUT TEST SPLIT (80) ====================
    # --- Single-doc In-KB (20) ---
    {"id": 81, "split": "test", "type": "single", "question": "Nginx 日志里 $request_time 远大于 $upstream_response_time 说明瓶颈在哪里？", "gold_docs": ["nginx_502_504_runbook"]},
    {"id": 82, "split": "test", "type": "single", "question": "如何缓解 K8s 节点上 UDP DNS 引发的 nf_conntrack: table full 丢包？", "gold_docs": ["k8s_dns_coredns_troubleshoot"]},
    {"id": 83, "split": "test", "type": "single", "question": "排查 x509: certificate signed by unknown authority 证书报错第一步该查什么？", "gold_docs": ["k8s_ingress_tls_cert"]},
    {"id": 84, "split": "test", "type": "single", "question": "容器环境里怎样确认是否存在 cgroup CFS CPU 限流导致尾延迟变高？", "gold_docs": ["linux_cpu_load_high"]},
    {"id": 85, "split": "test", "type": "single", "question": "怎样找出已经被 rm 删除但进程仍然占用句柄导致磁盘不释放的幽灵文件？", "gold_docs": ["linux_disk_io_full"]},
    {"id": 86, "split": "test", "type": "single", "question": "高频短连接为什么会报 EADDRNOTAVAIL，首选根治方式是什么？", "gold_docs": ["tcp_timewait_port_exhaustion"]},
    {"id": 87, "split": "test", "type": "single", "question": "RabbitMQ 生产环境为了防止毒丸消息无限重投，需要配置哪两个参数/组件？", "gold_docs": ["rabbitmq_queue_backlog"]},
    {"id": 88, "split": "test", "type": "single", "question": "Kafka 单批消费超过 max.poll.interval.ms 会引发什么连锁反应？", "gold_docs": ["kafka_rebalance_storm"]},
    {"id": 89, "split": "test", "type": "single", "question": "Redis Cluster 里做跨槽 MGET 报错 CROSSSLOT 应该用什么设计解决？", "gold_docs": ["redis_cluster_slot_migration"]},
    {"id": 90, "split": "test", "type": "single", "question": "Redis HotKey QPS 过高打爆单分片 CPU 时有哪些治理手段？", "gold_docs": ["redis_bigkey_hotkey_guide"]},
    {"id": 91, "split": "test", "type": "single", "question": "MySQL InnoDB 的 Next-Key Lock 由哪两种锁组成，作用是什么？", "gold_docs": ["mysql_mvcc_transaction_isolation"]},
    {"id": 92, "split": "test", "type": "single", "question": "核心订单库常说的 MySQL「双 1 配置」具体指哪两个参数？", "gold_docs": ["mysql_binlog_redo_undo"]},
    {"id": 93, "split": "test", "type": "single", "question": "为什么 Redis 释放分布式锁不能直接 DEL，必须用 Lua 脚本校验？", "gold_docs": ["distributed_lock_redlock_fencing"]},
    {"id": 94, "split": "test", "type": "single", "question": "如何利用状态机 CAS 条件更新实现支付下单接口幂等？", "gold_docs": ["idempotency_retry_design"]},
    {"id": 95, "split": "test", "type": "single", "question": "Alertmanager 中 group_by 和 inhibit_rules 分别用来解决什么告警问题？", "gold_docs": ["prometheus_alert_rules"]},
    {"id": 96, "split": "test", "type": "single", "question": "给 Agentic RAG 接 OpenTelemetry 追踪时，建议在 Span 里记录哪些自定义属性？", "gold_docs": ["opentelemetry_tracing_guide"]},
    {"id": 97, "split": "test", "type": "single", "question": "线上事故恢复后，要求在多少小时内产出无指责复盘（Blameless Postmortem）？", "gold_docs": ["oncall_escalation_sop"]},
    {"id": 98, "split": "test", "type": "single", "question": "混沌工程演练中 Abort Switch 熔断中止开关的触发条件是什么？", "gold_docs": ["chaos_engineering_gameday"]},
    {"id": 99, "split": "test", "type": "single", "question": "大模型后训练中，GRPO 相比 DPO 和 PPO 有什么核心优势？", "gold_docs": ["llm_dpo_rlhf_alignment"]},
    {"id": 100, "split": "test", "type": "single", "question": "怎么预防 RAG 知识库中恶意文档隐藏 HTML 注释引发的间接提示词注入？", "gold_docs": ["llm_prompt_injection_defense"]},
    # --- Cross-doc Multi-hop In-KB (12) ---
    {"id": 101, "split": "test", "type": "multihop", "question": "复盘 INC-2026-0514 后，团队对 CoreDNS、客户端连接池和 HPA 冷却窗口分别做了哪三项改造？", "gold_docs": ["incident_postmortem_2026_05", "k8s_hpa_autoscaling"]},
    {"id": 102, "split": "test", "type": "multihop", "question": "为什么 INC-2026-0903 中 Kafka 升级期间会引发 18 笔重复扣款告警？需要用哪两种方案根治？", "gold_docs": ["incident_postmortem_2026_09", "idempotency_retry_design"]},
    {"id": 103, "split": "test", "type": "multihop", "question": "当 vLLM 跑长上下文时如何估算 KV Cache 显存，并避免重演 INC-2026-1119 的抢占重启事故？", "gold_docs": ["llm_kv_cache_paged_attention", "incident_postmortem_2026_11"]},
    {"id": 104, "split": "test", "type": "multihop", "question": "为什么 CrossEncoder.predict() 的默认行为导致了 INC-2026-1208 中域外得分卡在 0.50-0.54？应该怎样修复？", "gold_docs": ["rag_hybrid_rrf_rerank", "incident_postmortem_2026_12"]},
    {"id": 105, "split": "test", "type": "multihop", "question": "如果单卡 24G 显存要部署 32B 模型，该选哪类 4-bit 量化方案？为什么还要结合 Prefix Caching 降显存？", "gold_docs": ["llm_quantization_awq_gptq_nf4", "llm_kv_cache_paged_attention"]},
    {"id": 106, "split": "test", "type": "multihop", "question": "RAG Parent-Child 小块检索大块召回策略，如何与标题感知前缀配合提升长技术文档的 Recall@5？", "gold_docs": ["rag_parent_child_chunking", "rag_hybrid_rrf_rerank"]},
    {"id": 107, "split": "test", "type": "multihop", "question": "为了防备数据库误删与勒索攻击，3-2-1 备份原则如何配合 XtraBackup 和 mysqlbinlog 实现 PITR？", "gold_docs": ["database_backup_pitr_dr", "mysql_binlog_redo_undo"]},
    {"id": 108, "split": "test", "type": "multihop", "question": "在 API 安全基线里，防范 Webhook SSRF 与防止对象越权 BOLA 的关键措施各是什么？", "gold_docs": ["api_security_owasp_top10", "api_auth_jwt_oauth"]},
    {"id": 109, "split": "test", "type": "multihop", "question": "做多模态医疗/病理数据主动学习时，为什么要在 InternVL2.5 前面先放冻结的 BioMedCLIP/PLIP？", "gold_docs": ["vlm_internvl_clip_alignment"]},
    {"id": 110, "split": "test", "type": "multihop", "question": "排查线上接口 P99 突然升高时，怎么串联 Prometheus 烧毁率告警、W3C traceparent 链路追踪和 On-Call 止血 SOP？", "gold_docs": ["prometheus_alert_rules", "opentelemetry_tracing_guide", "oncall_escalation_sop"]},
    {"id": 111, "split": "test", "type": "multihop", "question": "训练 Qwen 模型做 SFT/DPO 对齐时，怎么同时防范测试集数据泄漏与多卡 NCCL 显存 OOM？", "gold_docs": ["llm_dpo_rlhf_alignment", "gpu_nccl_ddp_troubleshoot"]},
    {"id": 112, "split": "test", "type": "multihop", "question": "在强一致资金扣减场景下，为什么 Redis 分布式锁不够安全，而必须用 Fencing Token 或 DB 乐观锁？", "gold_docs": ["distributed_lock_redlock_fencing", "idempotency_retry_design"]},
    # --- Tool / Error-code In-KB (8) ---
    {"id": 113, "split": "test", "type": "tool", "question": "线上容器退出码 137（ERR_OOM_137）怎么定位是不是 cgroup limit 太小？", "gold_docs": ["k8s_oomkill_runbook"]},
    {"id": 114, "split": "test", "type": "tool", "question": "应用日志报 ERR_MYSQL_1213 死锁回滚，应该如何避免事务锁顺序冲突？", "gold_docs": ["mysql_deadlock_guide"]},
    {"id": 115, "split": "test", "type": "tool", "question": "ERR_REDIS_OOM 出现后如何调整 maxmemory-policy 避免业务写中断？", "gold_docs": ["redis_memory_eviction"]},
    {"id": 116, "split": "test", "type": "tool", "question": "API 网关大量返回 ERR_GW_429 时应该如何做令牌桶调优与客户端退避？", "gold_docs": ["api_rate_limiting"]},
    {"id": 117, "split": "test", "type": "tool", "question": "微服务的 ERR_GRPC_14 报错怎么搭配断路器和重试解决？", "gold_docs": ["grpc_retry_circuit_breaker"]},
    {"id": 118, "split": "test", "type": "tool", "question": "帮我算一下 99.5% 的月度可用率（30 天）最多能停机多少分钟？", "gold_docs": ["observability_slo_sla"]},
    {"id": 119, "split": "test", "type": "tool", "question": "99.95% 可用性在 7 天统计窗口内允许停机多少秒？", "gold_docs": ["observability_slo_sla"]},
    {"id": 120, "split": "test", "type": "tool", "question": "计算 99.9% SLO 在 90 天一个季度内的停机预算（分钟）。", "gold_docs": ["observability_slo_sla"]},
    # --- HARD Near-Domain Out-of-KB Confusables (20) ---
    {"id": 121, "split": "test", "type": "hard_ook", "question": "AWS ECS Fargate 和 EKS 在弹性扩缩容和冷启动成本上有什么区别？"},
    {"id": 122, "split": "test", "type": "hard_ook", "question": "Apache Pulsar 的 BookKeeper 存储计算分离架构相比 Kafka 有何优缺点？"},
    {"id": 123, "split": "test", "type": "hard_ook", "question": "HashiCorp Consul 服务网格与 etcd 在 Raft 一致性选主实现上有何差异？"},
    {"id": 124, "split": "test", "type": "hard_ook", "question": "Oracle RAC 共享存储集群出现 gc buffer busy acquire 等待事件怎么处理？"},
    {"id": 125, "split": "test", "type": "hard_ook", "question": "Hadoop HDFS NameNode 联邦与小文件合并 HAR Archive 怎么优化内存？"},
    {"id": 126, "split": "test", "type": "hard_ook", "question": "TiDB TiKV 的 Region Split 热点调度与 Placement Rules 怎么配置？"},
    {"id": 127, "split": "test", "type": "hard_ook", "question": "InfluxDB TSM 存储引擎的高基数（High Cardinality）标签爆炸怎么缓解？"},
    {"id": 128, "split": "test", "type": "hard_ook", "question": "React 18 的 Concurrent Rendering 和 useTransition 是如何防止长列表卡顿的？"},
    {"id": 129, "split": "test", "type": "hard_ook", "question": "Flutter 渲染引擎从 Skia 迁移到 Impeller 后如何减少 Shader 编译卡顿？"},
    {"id": 130, "split": "test", "type": "hard_ook", "question": "Spring Boot 3 集成 GraalVM Native Image 编译时反射元数据怎么配置？"},
    {"id": 131, "split": "test", "type": "hard_ook", "question": "Unity DOTS ECS 架构的 Burst Compiler 和 Job System 怎么做多线程并行？"},
    {"id": 132, "split": "test", "type": "hard_ook", "question": "Kubernetes ArgoCD 的 Sync Wave 与 Hook 怎么控制复杂微服务的发布顺序？"},
    {"id": 133, "split": "test", "type": "hard_ook", "question": "DuckDB 在本地读取 100GB Parquet 文件时怎么做向量化下推和内存溢出保护？"},
    {"id": 134, "split": "test", "type": "hard_ook", "question": "Azure OpenAI 的 PTU 预置吞吐量配额与按 Token 计费该如何换算？"},
    {"id": 135, "split": "test", "type": "hard_ook", "question": "LangChain 的 LCEL RunnableParallel 和 LangGraph Checkpointer 在持久化上怎么选？"},
    {"id": 136, "split": "test", "type": "hard_ook", "question": "Ray Train 在多机训练中如何配合 Object Store 零拷贝传输大张量？"},
    {"id": 137, "split": "test", "type": "hard_ook", "question": "3D Gaussian Splatting 渲染时怎么剪枝低透明度高斯球提升帧率？"},
    {"id": 138, "split": "test", "type": "hard_ook", "question": "Zig 语言的 comptime 编译期求值与自定义 Allocator 设计范式是什么？"},
    {"id": 139, "split": "test", "type": "hard_ook", "question": "SQLite WAL 模式开启后出现 checkpoint 阻塞与 -wal 文件膨胀如何修复？"},
    {"id": 140, "split": "test", "type": "hard_ook", "question": "WebRTC ICE/STUN/TURN 打洞失败在对称 NAT 网络下怎么回退中继？"},
    # --- Pure Irrelevant Out-of-KB (20) ---
    {"id": 141, "split": "test", "type": "out_of_kb", "question": "公司班车晚上九点发往回龙观方向的是哪辆车？"},
    {"id": 142, "split": "test", "type": "out_of_kb", "question": "明天北京朝阳区的空气质量指数 AQI 适合户外跑步吗？"},
    {"id": 143, "split": "test", "type": "out_of_kb", "question": "试用期员工可以请带薪年假吗，需要提前几天申请？"},
    {"id": 144, "split": "test", "type": "out_of_kb", "question": "手冲咖啡粉水比 1:15 和水温 92 度冲出来的酸度怎么样？"},
    {"id": 145, "split": "test", "type": "out_of_kb", "question": "NBA 历史上单场得分最高的球员是谁，拿了多少分？"},
    {"id": 146, "split": "test", "type": "out_of_kb", "question": "公司团建经费每个人每个季度报销额度是多少钱？"},
    {"id": 147, "split": "test", "type": "out_of_kb", "question": "英短蓝猫绝育手术后需要戴伊丽莎白圈多少天？"},
    {"id": 148, "split": "test", "type": "out_of_kb", "question": "高铁一等座和商务座的座椅宽度以及餐食标准有什么差别？"},
    {"id": 149, "split": "test", "type": "out_of_kb", "question": "公积金贷款和商业贷款组合贷怎么计算月供？"},
    {"id": 150, "split": "test", "type": "out_of_kb", "question": "单反相机拍人像虚化用 50mm f/1.8 还是 85mm f/1.4 更合适？"},
    {"id": 151, "split": "test", "type": "out_of_kb", "question": "公司茶水间咖啡机缺豆子了应该找行政哪个同事补充？"},
    {"id": 152, "split": "test", "type": "out_of_kb", "question": "去大理洱海环湖骑行顺时针还是逆时针风景更好？"},
    {"id": 153, "split": "test", "type": "out_of_kb", "question": "雅思口语考试 Part 2 有哪些高频话题和准备技巧？"},
    {"id": 154, "split": "test", "type": "out_of_kb", "question": "如何挑选性价比高的机械键盘轴体，红轴和茶轴手感差多少？"},
    {"id": 155, "split": "test", "type": "out_of_kb", "question": "牙齿做冷光美白之后需要注意哪些饮食禁忌？"},
    {"id": 156, "split": "test", "type": "out_of_kb", "question": "请推荐几本适合周末阅读的中国古代历史通俗读物。"},
    {"id": 157, "split": "test", "type": "out_of_kb", "question": "五公里跑进 25 分钟应该怎么安排每周间歇跑训练计划？"},
    {"id": 158, "split": "test", "type": "out_of_kb", "question": "多肉植物夏天休眠期需要彻底断水还是偶尔喷雾？"},
    {"id": 159, "split": "test", "type": "out_of_kb", "question": "请帮我写一段幽默风趣的婚礼伴郎致辞开场白。"},
    {"id": 160, "split": "test", "type": "out_of_kb", "question": "个人所得税年度汇算清缴什么时候截止办理？"},
]


def main():
    assert len(BENCHMARK) == 160, f"Expected 160, got {len(BENCHMARK)}"
    cal = [x for x in BENCHMARK if x["split"] == "calibration"]
    tst = [x for x in BENCHMARK if x["split"] == "test"]
    assert len(cal) == 80 and len(tst) == 80
    OUT_PATH.write_text(json.dumps(BENCHMARK, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved {OUT_PATH}: total={len(BENCHMARK)} (cal={len(cal)}, test={len(tst)})")


if __name__ == "__main__":
    main()
