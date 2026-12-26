"""4-way RAG ablation benchmark: BM25 vs Dense vs Hybrid+RRF vs Hybrid+RRF+Rerank+Agentic."""
from __future__ import annotations

import json
import statistics
import sys
import time
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from data.build_corpus import main as build_corpus_main
from src.agent_graph import AgenticRAGPipeline
from src.chunker import load_corpus_chunks
from src.config import BENCHMARK_PATH, CORPUS_DIR, INDEX_DIR, RERANK_MIN_SIGMOID
from src.reranker import CrossEncoderReranker
from src.retriever import HybridRetriever


def calc_recall_and_mrr(pred_doc_ids: list[str], gold_docs: list[str], k: int = 5) -> tuple[float, float]:
    if not gold_docs:
        return 0.0, 0.0
    # Deduplicate doc_ids preserving rank order
    seen = []
    for d in pred_doc_ids:
        if d not in seen:
            seen.append(d)
    top = seen[:k]
    hits = len(set(top) & set(gold_docs))
    recall = hits / len(set(gold_docs))
    mrr = 0.0
    for r, d in enumerate(top, 1):
        if d in gold_docs:
            mrr = 1.0 / r
            break
    return recall, mrr


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    idx = min(len(s) - 1, int(round((p / 100.0) * (len(s) - 1))))
    return s[idx]


def main():
    if not BENCHMARK_PATH.exists() or not any(CORPUS_DIR.glob("*.md")):
        build_corpus_main()

    chunks = load_corpus_chunks(CORPUS_DIR)
    print(f"Loaded {len(chunks)} chunks from {CORPUS_DIR}")

    retriever = HybridRetriever()
    retriever.build_index(chunks)
    retriever.save(INDEX_DIR)
    reranker = CrossEncoderReranker()
    agent = AgenticRAGPipeline(retriever=retriever, reranker=reranker, min_relevance=RERANK_MIN_SIGMOID)

    benchmark = json.loads(BENCHMARK_PATH.read_text(encoding="utf-8"))
    in_kb = [b for b in benchmark if b["type"] != "out_of_kb"]
    out_kb = [b for b in benchmark if b["type"] == "out_of_kb"]
    print(f"Benchmark: {len(in_kb)} in-KB (20 single + 15 multi-hop), {len(out_kb)} out-of-KB")

    methods = {}

    # 1. BM25-only
    rec_list, mrr_list, lats = [], [], []
    for item in in_kb:
        t0 = time.perf_counter()
        res = retriever.search_bm25(item["question"], top_k=10)
        lats.append((time.perf_counter() - t0) * 1000)
        docs = [r["chunk"].doc_id for r in res]
        rec, mrr = calc_recall_and_mrr(docs, item["gold_docs"], k=5)
        rec_list.append(rec); mrr_list.append(mrr)
    methods["BM25-only"] = {
        "recall@5": round(statistics.mean(rec_list) * 100, 2),
        "mrr@5": round(statistics.mean(mrr_list), 4),
        "refusal_acc": 0.0,
        "citation_rate": 0.0,
        "p50_ms": round(percentile(lats, 50), 1),
        "p95_ms": round(percentile(lats, 95), 1),
    }
    print("BM25-only:", methods["BM25-only"])

    # 2. Dense-only (FAISS + bge-small-zh-v1.5)
    rec_list, mrr_list, lats = [], [], []
    for item in in_kb:
        t0 = time.perf_counter()
        res = retriever.search_dense(item["question"], top_k=10)
        lats.append((time.perf_counter() - t0) * 1000)
        docs = [r["chunk"].doc_id for r in res]
        rec, mrr = calc_recall_and_mrr(docs, item["gold_docs"], k=5)
        rec_list.append(rec); mrr_list.append(mrr)
    methods["Dense-only"] = {
        "recall@5": round(statistics.mean(rec_list) * 100, 2),
        "mrr@5": round(statistics.mean(mrr_list), 4),
        "refusal_acc": 0.0,
        "citation_rate": 0.0,
        "p50_ms": round(percentile(lats, 50), 1),
        "p95_ms": round(percentile(lats, 95), 1),
    }
    print("Dense-only:", methods["Dense-only"])

    # 3. Hybrid + RRF (no reranker)
    rec_list, mrr_list, lats = [], [], []
    for item in in_kb:
        t0 = time.perf_counter()
        res = retriever.search_hybrid_rrf(item["question"], top_k=10)
        lats.append((time.perf_counter() - t0) * 1000)
        docs = [r["chunk"].doc_id for r in res]
        rec, mrr = calc_recall_and_mrr(docs, item["gold_docs"], k=5)
        rec_list.append(rec); mrr_list.append(mrr)
    methods["Hybrid+RRF"] = {
        "recall@5": round(statistics.mean(rec_list) * 100, 2),
        "mrr@5": round(statistics.mean(mrr_list), 4),
        "refusal_acc": 0.0,
        "citation_rate": 0.0,
        "p50_ms": round(percentile(lats, 50), 1),
        "p95_ms": round(percentile(lats, 95), 1),
    }
    print("Hybrid+RRF:", methods["Hybrid+RRF"])

    # 4. Full Agentic Corrective RAG (Rewrite + Hybrid+RRF + BGE-Reranker + Relevance Gate + Citations)
    rec_list, mrr_list, single_rec, mh_rec = [], [], [], []
    lats_in, lats_all = [], []
    cite_hits = 0
    in_kb_false_refusal = 0
    detailed = []
    for item in in_kb:
        out = agent.run(item["question"], generate_answer=True)
        lats_in.append(out["latency_ms"]); lats_all.append(out["latency_ms"])
        docs = [c["doc_id"] for c in out["citations"]]
        rec, mrr = calc_recall_and_mrr(docs, item["gold_docs"], k=5)
        rec_list.append(rec); mrr_list.append(mrr)
        if item["type"] == "single":
            single_rec.append(rec)
        else:
            mh_rec.append(rec)
        if out["refused"]:
            in_kb_false_refusal += 1
        elif "[" in out["answer"] and "]" in out["answer"]:
            cite_hits += 1
        detailed.append({"id": item["id"], "type": item["type"], "recall@5": rec, "mrr@5": mrr, "refused": out["refused"], "top_score": out["top_rerank_score"], "latency_ms": out["latency_ms"], "tools": out["tool_traces"]})
        print(f"  [IN #{item['id']:02d}] {item['type']:8s} R@5={rec:.2f} MRR={mrr:.2f} score={out['top_rerank_score']:.3f} refused={out['refused']} {out['latency_ms']:.0f}ms")

    refused_ok = 0
    for item in out_kb:
        out = agent.run(item["question"], generate_answer=True)
        lats_all.append(out["latency_ms"])
        if out["refused"]:
            refused_ok += 1
        detailed.append({"id": item["id"], "type": "out_of_kb", "refused": out["refused"], "top_score": out["top_rerank_score"], "latency_ms": out["latency_ms"]})
        print(f"  [OOK #{item['id']:02d}] score={out['top_rerank_score']:.3f} refused={out['refused']} {out['latency_ms']:.0f}ms")

    methods["Hybrid+RRF+Rerank+Agentic"] = {
        "recall@5": round(statistics.mean(rec_list) * 100, 2),
        "single_recall@5": round(statistics.mean(single_rec) * 100, 2),
        "multihop_recall@5": round(statistics.mean(mh_rec) * 100, 2),
        "mrr@5": round(statistics.mean(mrr_list), 4),
        "refusal_acc": round(refused_ok / len(out_kb) * 100, 2),
        "false_refusal_rate": round(in_kb_false_refusal / len(in_kb) * 100, 2),
        "citation_rate": round(cite_hits / max(len(in_kb) - in_kb_false_refusal, 1) * 100, 2),
        "p50_ms": round(percentile(lats_all, 50), 1),
        "p95_ms": round(percentile(lats_all, 95), 1),
        "retrieval_only_note": "Full pipeline includes LLM routing + answer synthesis latency",
    }
    print("Full Agentic:", methods["Hybrid+RRF+Rerank+Agentic"])

    rep_dir = ROOT / "reports"
    rep_dir.mkdir(parents=True, exist_ok=True)
    with open(rep_dir / "ablation_results.json", "w", encoding="utf-8") as f:
        json.dump({"chunks": len(chunks), "methods": methods, "detailed": detailed}, f, ensure_ascii=False, indent=2)

    # Plot clean bar chart (use English labels to avoid missing CJK fonts on Linux)
    names = ["BM25-only", "Dense-only", "Hybrid+RRF", "Agentic\n(RRF+Rerank)"]
    recalls = [methods[k]["recall@5"] for k in ["BM25-only", "Dense-only", "Hybrid+RRF", "Hybrid+RRF+Rerank+Agentic"]]
    mrrs = [methods[k]["mrr@5"] * 100 for k in ["BM25-only", "Dense-only", "Hybrid+RRF", "Hybrid+RRF+Rerank+Agentic"]]

    fig, axes = plt.subplots(1, 2, figsize=(9.5, 4.0), dpi=160)
    colors = ["#94a3b8", "#60a5fa", "#34d399", "#1B365D"]
    b1 = axes[0].bar(names, recalls, color=colors, width=0.58)
    axes[0].set_title("Recall@5 (%) on 35 In-KB Queries", fontsize=11, fontweight="bold")
    axes[0].set_ylim(0, 112)
    axes[0].grid(axis="y", linestyle="--", alpha=0.4)
    for bar, val in zip(b1, recalls):
        axes[0].text(bar.get_x() + bar.get_width()/2, val + 1.5, f"{val:.1f}%", ha="center", fontsize=8.5, fontweight="bold")

    b2 = axes[1].bar(names, mrrs, color=colors, width=0.58)
    axes[1].set_title("MRR@5 (x100) on 35 In-KB Queries", fontsize=11, fontweight="bold")
    axes[1].set_ylim(0, 112)
    axes[1].grid(axis="y", linestyle="--", alpha=0.4)
    for bar, val in zip(b2, mrrs):
        axes[1].text(bar.get_x() + bar.get_width()/2, val + 1.5, f"{val/100:.3f}", ha="center", fontsize=8.5, fontweight="bold")

    plt.tight_layout()
    plt.savefig(rep_dir / "rag_ablation.png", dpi=160)
    plt.close()

    full = methods["Hybrid+RRF+Rerank+Agentic"]
    md = [
        "# `enterprise-agentic-rag` 四路消融评测报告",
        "",
        f"- **语料规模**：26 篇研发/SRE 中文 Markdown 技术文档，标题感知切分共 **{len(chunks)}** 个 Chunk",
        "- **评测集**：50 道标注题（20 道单文档/错误码 + 15 道跨文档多跳 + 15 道域外拒答）",
        "- **模型组合**：Embedding `BAAI/bge-small-zh-v1.5` ｜ Reranker `BAAI/bge-reranker-base` ｜ LLM `qwen3.6:27b-mtp-q4_K_M`",
        "",
        "## 四路对比结果",
        "",
        "| 方案 | Recall@5 (%) ↑ | MRR@5 ↑ | 域外拒答准确率 (%) ↑ | 引用标注率 (%) ↑ | P50 延迟 (ms) | P95 延迟 (ms) |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
        f"| BM25-only | {methods['BM25-only']['recall@5']} | {methods['BM25-only']['mrr@5']:.4f} | — | — | {methods['BM25-only']['p50_ms']} | {methods['BM25-only']['p95_ms']} |",
        f"| Dense-only (FAISS) | {methods['Dense-only']['recall@5']} | {methods['Dense-only']['mrr@5']:.4f} | — | — | {methods['Dense-only']['p50_ms']} | {methods['Dense-only']['p95_ms']} |",
        f"| Hybrid + RRF | {methods['Hybrid+RRF']['recall@5']} | {methods['Hybrid+RRF']['mrr@5']:.4f} | — | — | {methods['Hybrid+RRF']['p50_ms']} | {methods['Hybrid+RRF']['p95_ms']} |",
        f"| **Agentic (RRF + Rerank + Gate)** | **{full['recall@5']}** | **{full['mrr@5']:.4f}** | **{full['refusal_acc']}** | **{full['citation_rate']}** | {full['p50_ms']} | {full['p95_ms']} |",
        "",
        "## 细粒度表现（Agentic 全链路）",
        f"- **单文档事实题 Recall@5**：`{full['single_recall@5']}%`",
        f"- **跨文档多跳题 Recall@5**：`{full['multihop_recall@5']}%`",
        f"- **域内误拒率（False Refusal）**：`{full['false_refusal_rate']}%`",
        f"- **域外拒答准确率（15 题）**：`{full['refusal_acc']}%`（{refused_ok}/{len(out_kb)}）",
        "",
        "![RAG 消融对比](rag_ablation.png)",
    ]
    (rep_dir / "EVAL_REPORT.md").write_text("\n".join(md), encoding="utf-8")
    print("Saved reports/EVAL_REPORT.md and reports/rag_ablation.png")


if __name__ == "__main__":
    main()
