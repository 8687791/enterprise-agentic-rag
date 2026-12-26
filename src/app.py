"""Async FastAPI server for Agentic RAG Studio:
- Real-time SSE streaming with step-by-step Agent pipeline events
- Knowledge base CRUD (list, inspect chunks, ingest markdown, multipart upload, delete + reindex)
- Evaluation dashboard API (real verified ablation_results.json + score distributions)
- SQLite chat history & hot cache management
- Enterprise tool sandbox API
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncGenerator

import httpx
from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from src.agent_graph import RUNBOOK_ERROR_CODES, AgenticRAGPipeline, execute_tool
from src.chunker import chunk_markdown, load_corpus_chunks
from src.config import (
    CORPUS_DIR,
    DB_PATH,
    INDEX_DIR,
    OLLAMA_BASE_URL,
    OLLAMA_MODEL,
    PROJECT_ROOT,
    RERANK_MIN_SIGMOID,
)
from src.reranker import CrossEncoderReranker
from src.retriever import HybridRetriever

retriever: HybridRetriever | None = None
reranker: CrossEncoderReranker | None = None
pipeline: AgenticRAGPipeline | None = None

REPORTS_DIR = PROJECT_ROOT / "reports"
SAFE_DOC_ID_RE = re.compile(r"^[a-zA-Z0-9_\-\u4e00-\u9fff]{1,80}$")


def _init_log_db() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(str(DB_PATH)) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS chat_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                query_hash TEXT NOT NULL,
                query TEXT NOT NULL,
                answer TEXT NOT NULL,
                citations_json TEXT NOT NULL,
                refused INTEGER NOT NULL,
                latency_ms REAL NOT NULL,
                created_at REAL NOT NULL
            )
            """
        )
        # Ensure extra metadata columns exist without breaking existing DBs
        cols = {row[1] for row in conn.execute("PRAGMA table_info(chat_logs)").fetchall()}
        if "top_score" not in cols:
            conn.execute("ALTER TABLE chat_logs ADD COLUMN top_score REAL DEFAULT 0.0")
        if "trace_json" not in cols:
            conn.execute("ALTER TABLE chat_logs ADD COLUMN trace_json TEXT DEFAULT '[]'")
        if "tools_json" not in cols:
            conn.execute("ALTER TABLE chat_logs ADD COLUMN tools_json TEXT DEFAULT '[]'")
        if "rewritten_query" not in cols:
            conn.execute("ALTER TABLE chat_logs ADD COLUMN rewritten_query TEXT DEFAULT ''")
        conn.commit()


def _sanitize_doc_id(raw_id: str) -> str:
    cleaned = re.sub(r"\.(md|txt)$", "", raw_id.strip(), flags=re.IGNORECASE)
    cleaned = re.sub(r"[^a-zA-Z0-9_\-\u4e00-\u9fff]+", "_", cleaned).strip("_")
    if not cleaned:
        raise HTTPException(status_code=400, detail="doc_id 非法，请使用字母/数字/中文/下划线")
    return cleaned[:80]


def _rebuild_full_index() -> int:
    assert retriever is not None
    chunks = load_corpus_chunks(CORPUS_DIR)
    retriever.build_index(chunks)
    retriever.save(INDEX_DIR)
    return len(chunks)


def _check_ollama() -> tuple[bool, str]:
    try:
        with httpx.Client(timeout=2.5) as client:
            r = client.get(f"{OLLAMA_BASE_URL.rstrip('/')}/api/tags")
            if r.status_code == 200:
                models = [m.get("name", "") for m in r.json().get("models", [])]
                return True, OLLAMA_MODEL if OLLAMA_MODEL in models else (models[0] if models else OLLAMA_MODEL)
    except Exception:
        pass
    return False, OLLAMA_MODEL


@asynccontextmanager
async def lifespan(app: FastAPI):
    global retriever, reranker, pipeline
    _init_log_db()
    retriever = HybridRetriever()
    if (INDEX_DIR / "chunks.json").exists() and (INDEX_DIR / "dense.faiss").exists():
        retriever.load(INDEX_DIR)
    else:
        chunks = load_corpus_chunks(CORPUS_DIR)
        if chunks:
            retriever.build_index(chunks)
            retriever.save(INDEX_DIR)
    reranker = CrossEncoderReranker()
    pipeline = AgenticRAGPipeline(retriever=retriever, reranker=reranker)
    yield


app = FastAPI(title="Agentic RAG Studio", version="2.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

static_dir = PROJECT_ROOT / "static"
if static_dir.exists():
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")


class ChatRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=2000)
    use_cache: bool = True
    min_relevance: float | None = Field(default=None, ge=0.0, le=1.0)
    top_k: int | None = Field(default=None, ge=1, le=10)


class IngestRequest(BaseModel):
    doc_id: str = Field(..., min_length=1, max_length=80)
    title: str = Field(..., min_length=1, max_length=160)
    content: str = Field(..., min_length=10)
    tags: list[str] = Field(default_factory=list)


class ToolTestRequest(BaseModel):
    tool_name: str
    args: dict = Field(default_factory=dict)


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
        '<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">'
        '<stop offset="0%" stop-color="#2563EB"/><stop offset="100%" stop-color="#0EA5E9"/>'
        '</linearGradient></defs>'
        '<rect width="32" height="32" rx="8" fill="url(#g)"/>'
        '<text x="16" y="22" font-family="Arial,sans-serif" font-size="18" font-weight="700" fill="#fff" text-anchor="middle">R</text>'
        '</svg>'
    )
    return Response(content=svg, media_type="image/svg+xml")


@app.get("/")
def index():
    html = static_dir / "index.html"
    if html.exists():
        return FileResponse(str(html))
    return {"service": "Agentic RAG Studio", "status": "ok"}


@app.get("/health")
def health():
    ollama_ok, active_model = _check_ollama()
    doc_ids = {c.doc_id for c in retriever.chunks} if retriever else set()
    return {
        "status": "ok",
        "docs": len(doc_ids),
        "chunks": len(retriever.chunks) if retriever else 0,
        "embed_model": retriever.embed_model_name if retriever else "",
        "rerank_model": reranker.model_name if reranker else "",
        "ollama_online": ollama_ok,
        "llm_model": active_model,
        "default_min_relevance": RERANK_MIN_SIGMOID,
    }


def _save_chat_log(q_hash: str, query: str, res: dict) -> int:
    with sqlite3.connect(str(DB_PATH)) as conn:
        cur = conn.execute(
            """
            INSERT INTO chat_logs
                (query_hash, query, answer, citations_json, refused, latency_ms, created_at,
                 top_score, trace_json, tools_json, rewritten_query)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                q_hash,
                query,
                res["answer"],
                json.dumps(res.get("citations", []), ensure_ascii=False),
                int(res.get("refused", False)),
                float(res.get("latency_ms", 0.0)),
                time.time(),
                float(res.get("top_rerank_score", 0.0)),
                json.dumps(res.get("agent_trace", []), ensure_ascii=False),
                json.dumps(res.get("tool_traces", []), ensure_ascii=False),
                res.get("rewritten_query", ""),
            ),
        )
        conn.commit()
        return int(cur.lastrowid)


def _lookup_cache(q_hash: str) -> dict | None:
    with sqlite3.connect(str(DB_PATH)) as conn:
        row = conn.execute(
            """
            SELECT id, answer, citations_json, refused, latency_ms, top_score, trace_json, tools_json, rewritten_query
            FROM chat_logs WHERE query_hash = ? ORDER BY id DESC LIMIT 1
            """,
            (q_hash,),
        ).fetchone()
    if not row:
        return None
    return {
        "log_id": row[0],
        "answer": row[1],
        "citations": json.loads(row[2] or "[]"),
        "refused": bool(row[3]),
        "orig_latency_ms": row[4],
        "latency_ms": 0.6,
        "top_rerank_score": float(row[5] or 0.0),
        "agent_trace": json.loads(row[6] or "[]"),
        "tool_traces": json.loads(row[7] or "[]"),
        "rewritten_query": row[8] or "",
        "cache_hit": True,
    }


def _run_pipeline_with_overrides(query: str, min_relevance: float | None, top_k: int | None) -> dict:
    assert pipeline is not None
    old_min = pipeline.min_relevance
    try:
        if min_relevance is not None:
            pipeline.min_relevance = min_relevance
        res = pipeline.run(query, generate_answer=True)
        if top_k is not None and len(res.get("citations", [])) > top_k:
            res["citations"] = res["citations"][:top_k]
        return res
    finally:
        pipeline.min_relevance = old_min


@app.post("/api/chat")
def api_chat(req: ChatRequest):
    assert pipeline is not None
    q_hash = hashlib.sha256(req.query.strip().encode("utf-8")).hexdigest()[:24]
    use_cache = req.use_cache and req.min_relevance is None
    if use_cache:
        cached = _lookup_cache(q_hash)
        if cached:
            return {"query": req.query, **cached}

    res = _run_pipeline_with_overrides(req.query, req.min_relevance, req.top_k)
    res["cache_hit"] = False
    res["log_id"] = _save_chat_log(q_hash, req.query, res)
    return res


@app.post("/api/chat/stream")
async def api_chat_stream(req: ChatRequest):
    assert pipeline is not None

    def _sse(payload: dict) -> str:
        return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"

    async def event_gen() -> AsyncGenerator[str, None]:
        t0 = time.perf_counter()
        q_hash = hashlib.sha256(req.query.strip().encode("utf-8")).hexdigest()[:24]
        min_rel = req.min_relevance if req.min_relevance is not None else pipeline.min_relevance

        # Fast path: SQLite cache
        if req.use_cache and req.min_relevance is None:
            cached = _lookup_cache(q_hash)
            if cached:
                yield _sse({"type": "step", "node": "cache", "status": "done", "message": "命中 SQLite 热点缓存"})
                yield _sse({
                    "type": "plan",
                    "rewritten_query": cached["rewritten_query"] or req.query,
                    "sub_queries": [],
                    "tool_traces": cached["tool_traces"],
                    "cache_hit": True,
                })
                yield _sse({
                    "type": "retrieval",
                    "agent_trace": cached["agent_trace"],
                    "citations": cached["citations"],
                    "top_rerank_score": cached["top_rerank_score"],
                    "min_relevance": min_rel,
                    "passed_gate": not cached["refused"],
                })
                text = cached["answer"]
                for i in range(0, len(text), 22):
                    yield _sse({"type": "delta", "content": text[i : i + 22]})
                yield _sse({
                    "type": "done",
                    "refused": cached["refused"],
                    "latency_ms": cached["latency_ms"],
                    "orig_latency_ms": cached["orig_latency_ms"],
                    "cache_hit": True,
                    "log_id": cached["log_id"],
                })
                return

        yield _sse({"type": "step", "node": "rewrite", "status": "running", "message": "正在执行意图路由、查询改写与工具规划..."})
        old_min = pipeline.min_relevance
        try:
            pipeline.min_relevance = min_rel
            decision, tool_traces = pipeline._plan_and_rewrite(req.query)
            yield _sse({
                "type": "plan",
                "rewritten_query": decision.rewritten_query,
                "sub_queries": decision.sub_queries,
                "tool_traces": tool_traces,
                "cache_hit": False,
            })

            yield _sse({"type": "step", "node": "retrieve", "status": "running", "message": "正在执行 BM25 + FAISS 混合检索与 RRF(k=60) 融合..."})
            docs, passed_gate, trace = pipeline._grade_and_retrieve(req.query, decision)
            if req.top_k is not None:
                docs = docs[: req.top_k]

            citations = [
                {
                    "ref": f"[{i}]",
                    "doc_id": d["chunk"].doc_id,
                    "chunk_id": d["chunk"].chunk_id,
                    "title": d["chunk"].title,
                    "section": d["chunk"].section,
                    "rerank_score": round(d.get("rerank_score", 0.0), 4),
                    "bm25_rank": d.get("bm25_rank"),
                    "dense_rank": d.get("dense_rank"),
                    "rrf_score": round(d.get("rrf_score", 0.0), 5),
                    "excerpt": d["chunk"].content[:220],
                    "full_content": d["chunk"].content,
                }
                for i, d in enumerate(docs, 1)
            ]
            top_score = round(docs[0].get("rerank_score", 0.0), 4) if docs else 0.0
            yield _sse({
                "type": "retrieval",
                "agent_trace": trace,
                "citations": citations,
                "top_rerank_score": top_score,
                "min_relevance": min_rel,
                "passed_gate": passed_gate,
            })

            has_tool_success = any(
                t.get("ok") and t.get("tool") in ("lookup_runbook_code", "calculate_sla_budget")
                for t in tool_traces
            )
            refused = False
            if not passed_gate and not has_tool_success:
                refused = True
                yield _sse({"type": "step", "node": "gate", "status": "refused", "message": f"门控拦截 (top_score={top_score:.3f} < {min_rel:.2f})，触发主动拒答"})
                answer = (
                    f"抱歉，当前企业知识库中未检索到与该问题高度相关的依据（最高重排置信度 `{top_score:.3f}` < 阈值 `{min_rel:.2f}`），"
                    "为避免幻觉，系统已主动拒答。\n\n建议：\n- 补充更具体的组件名或错误码（如 `ERR_OOM_137`）\n"
                    "- 在「知识库管理」页面上传或新增相关规范文档\n- 若需放宽召回，可在右侧调整「拒答门控阈值」"
                )
            else:
                yield _sse({"type": "step", "node": "synthesize", "status": "running", "message": "通过门控，正在基于证据片段生成带引用回答..."})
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
                answer = pipeline._call_llm(
                    [
                        {"role": "system", "content": sys_msg},
                        {"role": "user", "content": f"参考资料：\n{context_str}\n\n问题：{req.query}"},
                    ],
                    max_tokens=850,
                    temp=0.0,
                )
                if any(phrase in answer for phrase in ["知识库中暂无相关依据", "未找到相关信息", "无法从提供的参考资料中"]):
                    refused = True
        finally:
            pipeline.min_relevance = old_min

        elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
        res_obj = {
            "query": req.query,
            "rewritten_query": decision.rewritten_query,
            "sub_queries": decision.sub_queries,
            "refused": refused,
            "passed_gate": passed_gate,
            "top_rerank_score": top_score,
            "answer": answer,
            "citations": citations,
            "tool_traces": tool_traces,
            "agent_trace": trace,
            "latency_ms": elapsed_ms,
        }
        log_id = _save_chat_log(q_hash, req.query, res_obj)

        step = 18
        for i in range(0, len(answer), step):
            yield _sse({"type": "delta", "content": answer[i : i + step]})
        yield _sse({
            "type": "done",
            "refused": refused,
            "latency_ms": elapsed_ms,
            "cache_hit": False,
            "log_id": log_id,
        })

    return StreamingResponse(event_gen(), media_type="text/event-stream")


# -------- Knowledge Base CRUD --------
@app.get("/api/documents")
def list_documents():
    assert retriever is not None
    grouped: dict[str, dict] = {}
    for c in retriever.chunks:
        entry = grouped.setdefault(
            c.doc_id,
            {
                "doc_id": c.doc_id,
                "title": c.title,
                "tags": c.tags,
                "chunk_count": 0,
                "char_count": 0,
                "sections": [],
            },
        )
        entry["chunk_count"] += 1
        entry["char_count"] += len(c.content)
        if c.section and c.section not in entry["sections"]:
            entry["sections"].append(c.section)
    docs = sorted(grouped.values(), key=lambda x: x["doc_id"])
    tag_counts: dict[str, int] = {}
    for doc in docs:
        for t in doc.get("tags", []):
            tag_counts[t] = tag_counts.get(t, 0) + 1
    tags_summary = sorted([{"tag": k, "count": v} for k, v in tag_counts.items()], key=lambda x: (-x["count"], x["tag"]))
    return {"total_docs": len(docs), "total_chunks": len(retriever.chunks), "tags_summary": tags_summary, "documents": docs}


@app.get("/api/documents/{doc_id}")
def get_document(doc_id: str):
    assert retriever is not None
    doc_path = CORPUS_DIR / f"{doc_id}.md"
    chunks = [c.to_dict() for c in retriever.chunks if c.doc_id == doc_id]
    if not doc_path.exists() and not chunks:
        raise HTTPException(status_code=404, detail="文档不存在")
    raw_content = doc_path.read_text(encoding="utf-8") if doc_path.exists() else ""
    return {
        "doc_id": doc_id,
        "title": chunks[0]["title"] if chunks else doc_id,
        "tags": chunks[0]["tags"] if chunks else [],
        "raw_markdown": raw_content,
        "chunks": chunks,
    }


@app.post("/api/documents/ingest")
def ingest_document(req: IngestRequest):
    assert retriever is not None
    doc_id = _sanitize_doc_id(req.doc_id)
    tags_str = ", ".join(t.strip() for t in req.tags if t.strip())
    md = f"---\ntitle: {req.title.strip()}\ntags: [{tags_str}]\n---\n{req.content.strip()}\n"
    CORPUS_DIR.mkdir(parents=True, exist_ok=True)
    doc_path = CORPUS_DIR / f"{doc_id}.md"
    existed = doc_path.exists()
    doc_path.write_text(md, encoding="utf-8")
    if existed:
        total = _rebuild_full_index()
        added = len(chunk_markdown(md, doc_id=doc_id, source_path=str(doc_path)))
    else:
        new_chunks = chunk_markdown(md, doc_id=doc_id, source_path=str(doc_path))
        added = retriever.add_chunks(new_chunks)
        retriever.save(INDEX_DIR)
        total = len(retriever.chunks)
    return {"ok": True, "doc_id": doc_id, "chunks_added": added, "total_chunks": total, "replaced": existed}


@app.post("/api/documents/upload")
async def upload_documents(files: list[UploadFile] = File(...)):
    assert retriever is not None
    CORPUS_DIR.mkdir(parents=True, exist_ok=True)
    uploaded: list[dict] = []
    for f in files:
        fname = f.filename or "doc.md"
        if not fname.lower().endswith((".md", ".txt", ".markdown")):
            raise HTTPException(status_code=400, detail=f"仅支持 .md / .txt 文件: {fname}")
        raw_bytes = await f.read()
        try:
            text = raw_bytes.decode("utf-8")
        except UnicodeDecodeError:
            text = raw_bytes.decode("gbk", errors="replace")
        doc_id = _sanitize_doc_id(Path(fname).stem)
        doc_path = CORPUS_DIR / f"{doc_id}.md"
        if not text.lstrip().startswith("---"):
            title = Path(fname).stem
            text = f"---\ntitle: {title}\ntags: [uploaded]\n---\n{text.strip()}\n"
        doc_path.write_text(text, encoding="utf-8")
        chunks = chunk_markdown(text, doc_id=doc_id, source_path=str(doc_path))
        uploaded.append({"doc_id": doc_id, "filename": fname, "chunks": len(chunks)})

    total = _rebuild_full_index()
    return {"ok": True, "uploaded": uploaded, "total_chunks": total}


@app.delete("/api/documents/{doc_id}")
def delete_document(doc_id: str):
    doc_path = CORPUS_DIR / f"{doc_id}.md"
    if not doc_path.exists():
        raise HTTPException(status_code=404, detail="文档不存在")
    doc_path.unlink()
    total = _rebuild_full_index()
    return {"ok": True, "deleted": doc_id, "total_chunks": total}


# -------- Metrics, History, Eval, Tools --------
@app.get("/api/metrics")
def api_metrics():
    ollama_ok, active_model = _check_ollama()
    with sqlite3.connect(str(DB_PATH)) as conn:
        row = conn.execute(
            "SELECT COUNT(*), COALESCE(AVG(latency_ms), 0), COALESCE(SUM(refused), 0) FROM chat_logs"
        ).fetchone()
    doc_ids = {c.doc_id for c in retriever.chunks} if retriever else set()
    return {
        "total_queries": int(row[0]),
        "avg_latency_ms": round(float(row[1]), 1),
        "refused_count": int(row[2]),
        "total_docs": len(doc_ids),
        "total_chunks": len(retriever.chunks) if retriever else 0,
        "ollama_online": ollama_ok,
        "llm_model": active_model,
    }


@app.get("/api/history")
def list_history(limit: int = Query(default=50, ge=1, le=200), q: str = ""):
    with sqlite3.connect(str(DB_PATH)) as conn:
        if q.strip():
            like = f"%{q.strip()}%"
            rows = conn.execute(
                """
                SELECT id, query, answer, citations_json, refused, latency_ms, created_at, top_score, rewritten_query
                FROM chat_logs WHERE query LIKE ? OR answer LIKE ?
                ORDER BY id DESC LIMIT ?
                """,
                (like, like, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT id, query, answer, citations_json, refused, latency_ms, created_at, top_score, rewritten_query
                FROM chat_logs ORDER BY id DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
    items = [
        {
            "id": r[0],
            "query": r[1],
            "answer": r[2],
            "citation_count": len(json.loads(r[3] or "[]")),
            "citations": json.loads(r[3] or "[]"),
            "refused": bool(r[4]),
            "latency_ms": round(float(r[5]), 1),
            "created_at": r[6],
            "top_score": round(float(r[7] or 0.0), 4),
            "rewritten_query": r[8] or "",
        }
        for r in rows
    ]
    return {"items": items}


@app.delete("/api/history/{log_id}")
def delete_history_item(log_id: int):
    with sqlite3.connect(str(DB_PATH)) as conn:
        conn.execute("DELETE FROM chat_logs WHERE id = ?", (log_id,))
        conn.commit()
    return {"ok": True, "deleted": log_id}


@app.delete("/api/history")
def clear_history():
    with sqlite3.connect(str(DB_PATH)) as conn:
        conn.execute("DELETE FROM chat_logs")
        conn.commit()
    return {"ok": True}


@app.get("/api/eval")
def get_eval_report():
    path = REPORTS_DIR / "ablation_results.json"
    if not path.exists():
        return {"available": False}
    data = json.loads(path.read_text(encoding="utf-8"))
    detailed = data.get("detailed", [])
    in_kb = [d["top_score"] for d in detailed if d.get("type") in ("single", "multihop", "tool") and "top_score" in d]
    hard_ook = [d["top_score"] for d in detailed if d.get("type") == "hard_ook" and "top_score" in d]
    pure_ook = [d["top_score"] for d in detailed if d.get("type") == "out_of_kb" and "top_score" in d]
    all_ook = hard_ook + pure_ook
    return {
        "available": True,
        "version": data.get("version", "v1"),
        "docs": data.get("docs", 0),
        "chunks": data.get("chunks", 0),
        "benchmark_total": data.get("benchmark_total", len(detailed)),
        "calibration_size": data.get("calibration_size", 0),
        "test_size": data.get("test_size", 0),
        "calibrated_threshold": data.get("calibrated_threshold", RERANK_MIN_SIGMOID),
        "previous_threshold": data.get("previous_threshold", 0.35),
        "calibration_metrics": data.get("calibration_metrics"),
        "test_metrics": data.get("test_metrics"),
        "comparison_old_035": data.get("comparison_old_035"),
        "auroc": data.get("auroc"),
        "threshold_sweep": data.get("threshold_sweep", []),
        "live_dialogue_summary": data.get("live_dialogue_summary"),
        "score_summary": data.get("score_summary"),
        "methods": data.get("methods", {}),
        "detailed": detailed,
        "score_stats": {
            "in_kb_count": len(in_kb),
            "in_kb_min": round(min(in_kb), 4) if in_kb else 0,
            "in_kb_max": round(max(in_kb), 4) if in_kb else 0,
            "hard_ook_count": len(hard_ook),
            "hard_ook_min": round(min(hard_ook), 4) if hard_ook else 0,
            "hard_ook_max": round(max(hard_ook), 4) if hard_ook else 0,
            "pure_ook_count": len(pure_ook),
            "pure_ook_min": round(min(pure_ook), 4) if pure_ook else 0,
            "pure_ook_max": round(max(pure_ook), 4) if pure_ook else 0,
            "ook_count": len(all_ook),
            "ook_min": round(min(all_ook), 4) if all_ook else 0,
            "ook_max": round(max(all_ook), 4) if all_ook else 0,
            "in_kb_scores": in_kb,
            "hard_ook_scores": hard_ook,
            "pure_ook_scores": pure_ook,
            "ook_scores": all_ook,
        },
    }


@app.get("/api/tools")
def list_tools():
    return {
        "tools": [
            {
                "name": "lookup_runbook_code",
                "description": "根据企业标准错误码查询所属组件、原因摘要与关联 Runbook 文档",
                "schema": {"error_code": "ERR_OOM_137"},
                "known_codes": RUNBOOK_ERROR_CODES,
            },
            {
                "name": "calculate_sla_budget",
                "description": "根据目标 SLO 可用率与统计窗口计算允许停机预算（分钟/秒）",
                "schema": {"slo_percent": 99.95, "window_days": 30},
            },
        ]
    }


@app.post("/api/tools/test")
def test_tool(req: ToolTestRequest):
    ok, output, error = execute_tool(req.tool_name, req.args)
    return {"ok": ok, "output": output, "error": error}
