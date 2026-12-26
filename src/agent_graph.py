"""Agentic Corrective RAG State Machine with Pydantic Tool Calling & Self-Repair."""
from __future__ import annotations

import json
import re
import time
from typing import Any, Literal

import httpx
from pydantic import BaseModel, Field, ValidationError

from src.config import (
    LLM_TIMEOUT_SEC,
    MAX_AGENT_STEPS,
    OLLAMA_BASE_URL,
    OLLAMA_MODEL,
    RERANK_MIN_SIGMOID,
    RERANK_TOP_K,
)
from src.reranker import CrossEncoderReranker
from src.retriever import HybridRetriever


# -------- Pydantic-validated Enterprise Tools --------
RUNBOOK_ERROR_CODES = {
    "ERR_OOM_137": {"component": "Kubernetes", "summary": "容器因超过 cgroup memory limit 被 Linux OOM Killer 终止（exit code 137）", "doc_hint": "k8s_oomkill_runbook"},
    "ERR_MYSQL_1213": {"component": "MySQL", "summary": "InnoDB 检测到事务死锁并自动回滚代价较小的事务（ERROR 1213）", "doc_hint": "mysql_deadlock_guide"},
    "ERR_REDIS_OOM": {"component": "Redis", "summary": "Redis 达到 maxmemory 上限且淘汰策略拒绝写入（OOM command not allowed）", "doc_hint": "redis_memory_eviction"},
    "ERR_GW_429": {"component": "API Gateway", "summary": "触发令牌桶/滑动窗口限流策略（HTTP 429 Too Many Requests）", "doc_hint": "api_rate_limiting"},
    "ERR_GRPC_14": {"component": "gRPC", "summary": "UNAVAILABLE (code 14)：后端 Pod 摘除、连接重置或 DNS 抖动", "doc_hint": "grpc_retry_circuit_breaker"},
}


class RunbookCodeArgs(BaseModel):
    error_code: str = Field(..., min_length=3, max_length=32)


class SLABudgetArgs(BaseModel):
    slo_percent: float = Field(..., gt=0.0, lt=100.0, description="Target monthly availability percentage, e.g. 99.95")
    window_days: int = Field(default=30, ge=1, le=366)


def execute_tool(tool_name: str, raw_args: dict[str, Any]) -> tuple[bool, dict[str, Any], str]:
    """Validate arguments with Pydantic and execute deterministic helper tools."""
    try:
        if tool_name == "lookup_runbook_code":
            args = RunbookCodeArgs(**raw_args)
            code = args.error_code.strip().upper()
            info = RUNBOOK_ERROR_CODES.get(code)
            if not info:
                return True, {"found": False, "error_code": code, "known_codes": sorted(RUNBOOK_ERROR_CODES.keys())}, ""
            return True, {"found": True, "error_code": code, **info}, ""
        elif tool_name == "calculate_sla_budget":
            args = SLABudgetArgs(**raw_args)
            total_min = args.window_days * 24 * 60
            allowed_down = total_min * (1.0 - args.slo_percent / 100.0)
            return True, {
                "slo_percent": args.slo_percent,
                "window_days": args.window_days,
                "allowed_downtime_minutes": round(allowed_down, 2),
                "allowed_downtime_seconds": round(allowed_down * 60, 1),
            }, ""
        else:
            return False, {}, f"Unknown tool: {tool_name}"
    except ValidationError as exc:
        return False, {}, f"Schema validation error for {tool_name}: {exc}"


class RouteDecision(BaseModel):
    action: Literal["retrieve", "tool_and_retrieve"] = "retrieve"
    rewritten_query: str = ""
    sub_queries: list[str] = Field(default_factory=list)
    tool_name: str | None = None
    tool_args: dict[str, Any] = Field(default_factory=dict)


class AgenticRAGPipeline:
    """Explicit state machine: QueryRewrite -> HybridRetrieve -> Rerank -> Grade -> Fallback/Refuse/Synthesize."""

    def __init__(
        self,
        retriever: HybridRetriever,
        reranker: CrossEncoderReranker,
        base_url: str = OLLAMA_BASE_URL,
        model: str = OLLAMA_MODEL,
        min_relevance: float = RERANK_MIN_SIGMOID,
        max_steps: int = MAX_AGENT_STEPS,
    ):
        self.retriever = retriever
        self.reranker = reranker
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.min_relevance = min_relevance
        self.max_steps = max_steps

    def _call_llm(self, messages: list[dict[str, str]], max_tokens: int = 700, temp: float = 0.0) -> str:
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "think": False,
            "options": {"temperature": temp, "num_predict": max_tokens},
        }
        with httpx.Client(timeout=LLM_TIMEOUT_SEC) as client:
            resp = client.post(f"{self.base_url}/api/chat", json=payload)
            resp.raise_for_status()
            return resp.json()["message"]["content"].strip()

    def _plan_and_rewrite(self, query: str) -> tuple[RouteDecision, list[dict[str, Any]]]:
        """QueryRewrite + optional Tool Call planning with Pydantic schema self-repair."""
        prompt = (
            "你是企业研发/SRE知识库 Agent 路由器。请根据用户问题输出严格 JSON（不要加 markdown 以外的说明）：\n"
            "字段：action ('retrieve' 或 'tool_and_retrieve'), rewritten_query (优化后的检索问句), "
            "sub_queries (如果是跨主题多跳问题，拆成最多2个子查询字符串数组，否则[]), "
            "tool_name (可选: 'lookup_runbook_code' 或 'calculate_sla_budget' 或 null), "
            "tool_args (工具参数对象，无则{})。\n"
            "工具说明：\n"
            "- lookup_runbook_code: 参数 {\"error_code\": \"ERR_OOM_137\"}（仅当问题含明确 ERR_ 错误码时调用）\n"
            "- calculate_sla_budget: 参数 {\"slo_percent\": 99.95, \"window_days\": 30}（仅当问题要求计算 SLA/SLO 允许停机时长时调用）\n"
            "仅输出 JSON 对象。"
        )
        messages = [
            {"role": "system", "content": prompt},
            {"role": "user", "content": query},
        ]
        tool_traces: list[dict[str, Any]] = []
        decision = RouteDecision(rewritten_query=query)

        for attempt in range(2):
            try:
                raw = self._call_llm(messages, max_tokens=280, temp=0.0)
                m = re.search(r"\{.*\}", raw, flags=re.DOTALL)
                data = json.loads(m.group(0) if m else raw)
                decision = RouteDecision(**data)
                if not decision.rewritten_query:
                    decision.rewritten_query = query
                if decision.tool_name:
                    ok, out, err = execute_tool(decision.tool_name, decision.tool_args)
                    tool_traces.append({"tool": decision.tool_name, "args": decision.tool_args, "ok": ok, "output": out, "error": err, "attempt": attempt + 1})
                    if not ok and attempt == 0:
                        messages.append({"role": "assistant", "content": raw})
                        messages.append({"role": "user", "content": f"工具参数校验失败：{err}。请修正并只输出合法 JSON。"})
                        continue
                break
            except Exception as exc:
                tool_traces.append({"tool": "router_parse", "ok": False, "error": str(exc), "attempt": attempt + 1})
                if attempt == 0:
                    messages.append({"role": "user", "content": f"JSON 解析或校验失败：{exc}。请只输出合法 JSON。"})
                else:
                    decision = RouteDecision(rewritten_query=query)
        return decision, tool_traces

    def _grade_and_retrieve(
        self, query: str, decision: RouteDecision
    ) -> tuple[list[dict[str, Any]], bool, list[str]]:
        """Hybrid RRF + Cross-Encoder Rerank + Sub-query fallback + Relevance Gate."""
        trace: list[str] = []
        # 1. Primary retrieval using original + rewritten query
        candidates_map: dict[str, dict[str, Any]] = {}
        queries_to_run = [query]
        if decision.rewritten_query and decision.rewritten_query != query:
            queries_to_run.append(decision.rewritten_query)
        for sq in decision.sub_queries[:2]:
            if sq and sq not in queries_to_run:
                queries_to_run.append(sq)

        for q_i in queries_to_run[: self.max_steps]:
            trace.append(f"hybrid_retrieve({q_i[:40]})")
            for item in self.retriever.search_hybrid_rrf(q_i, top_k=10):
                cid = item["chunk"].chunk_id
                if cid not in candidates_map or item["rrf_score"] > candidates_map[cid]["rrf_score"]:
                    candidates_map[cid] = item

        merged = sorted(candidates_map.values(), key=lambda x: x["rrf_score"], reverse=True)[:15]
        trace.append(f"rerank({len(merged)} candidates)")
        reranked = self.reranker.rerank(query, merged, top_k=RERANK_TOP_K)

        top_score = reranked[0]["rerank_score"] if reranked else 0.0
        if top_score >= self.min_relevance:
            trace.append(f"grade=PASS(top_score={top_score:.3f})")
            return reranked, True, trace

        # Corrective fallback: retry retrieval with stripped/focused keywords if not already done
        trace.append(f"grade=LOW({top_score:.3f}), trying fallback")
        kw_query = re.sub(r"[？?！!，,。；;：:（）()\"']", " ", decision.rewritten_query or query)
        if kw_query.strip() and kw_query.strip() != query:
            fb_cands = self.retriever.search_hybrid_rrf(kw_query.strip(), top_k=12)
            fb_reranked = self.reranker.rerank(query, fb_cands, top_k=RERANK_TOP_K)
            fb_score = fb_reranked[0]["rerank_score"] if fb_reranked else 0.0
            if fb_score > top_score:
                reranked = fb_reranked
                top_score = fb_score

        passed = top_score >= self.min_relevance
        trace.append(f"final_grade={'PASS' if passed else 'REFUSE'}(top_score={top_score:.3f})")
        return reranked, passed, trace

    def run(self, query: str, generate_answer: bool = True) -> dict[str, Any]:
        t0 = time.perf_counter()
        decision, tool_traces = self._plan_and_rewrite(query)
        docs, passed_gate, trace = self._grade_and_retrieve(query, decision)

        # Allow pure tool queries (e.g., SLA calculator) even if KB docs score low
        has_tool_success = any(t.get("ok") and t.get("tool") in ("lookup_runbook_code", "calculate_sla_budget") for t in tool_traces)

        citations = [
            {
                "ref": f"[{i}]",
                "doc_id": d["chunk"].doc_id,
                "chunk_id": d["chunk"].chunk_id,
                "title": d["chunk"].title,
                "section": d["chunk"].section,
                "rerank_score": round(d.get("rerank_score", 0.0), 4),
                "excerpt": d["chunk"].content[:180],
            }
            for i, d in enumerate(docs, 1)
        ]

        refused = False
        answer = ""
        if not passed_gate and not has_tool_success:
            refused = True
            answer = (
                "抱歉，当前企业知识库中未检索到与该问题高度相关的依据，为避免幻觉，系统已主动拒答。"
                "请补充更具体的组件名/错误码，或通过文档导入接口添加相关规范。"
            )
        elif generate_answer:
            ctx_parts = []
            for i, d in enumerate(docs, 1):
                c = d["chunk"]
                ctx_parts.append(f"[{i}] 文档《{c.title}》（章节：{c.section} | id={c.doc_id}）：\n{c.content}")
            if tool_traces:
                ok_tools = [t for t in tool_traces if t.get("ok") and t.get("tool") in ("lookup_runbook_code", "calculate_sla_budget")]
                if ok_tools:
                    ctx_parts.append("[工具结果] " + json.dumps(ok_tools, ensure_ascii=False))
            context_str = "\n\n".join(ctx_parts)
            sys_msg = (
                "你是严谨的企业研发/SRE 技术助手。请仅依据提供的参考片段和工具结果回答用户问题；"
                "若参考资料确实未覆盖用户提问的核心事实，请直接回复“知识库中暂无相关依据”并拒答，切勿编造。"
                "每个关键结论请在句末使用方括号编号引用来源，如 [1]、[2]。"
            )
            answer = self._call_llm(
                [
                    {"role": "system", "content": sys_msg},
                    {"role": "user", "content": f"参考资料：\n{context_str}\n\n问题：{query}"},
                ],
                max_tokens=700,
                temp=0.0,
            )
            if any(phrase in answer for phrase in ["知识库中暂无相关依据", "未找到相关信息", "无法从提供的参考资料中"]):
                refused = True

        elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
        return {
            "query": query,
            "rewritten_query": decision.rewritten_query,
            "sub_queries": decision.sub_queries,
            "refused": refused,
            "passed_gate": passed_gate,
            "top_rerank_score": round(docs[0].get("rerank_score", 0.0), 4) if docs else 0.0,
            "answer": answer,
            "citations": citations,
            "tool_traces": tool_traces,
            "agent_trace": trace,
            "latency_ms": elapsed_ms,
        }
