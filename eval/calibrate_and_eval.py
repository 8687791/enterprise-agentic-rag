"""Zero-leakage threshold calibration (80 cal -> 80 held-out test) + 60-doc ablation + live LLM dialogue eval."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.agent_graph import AgenticRAGPipeline
from src.chunker import load_corpus_chunks
from src.config import CORPUS_DIR, DB_PATH, INDEX_DIR
from src.reranker import CrossEncoderReranker
from src.retriever import HybridRetriever

BENCH_V2 = ROOT / "data" / "eval_benchmark_v2.json"
REPORTS_DIR = ROOT / "reports"


def calc_recall_mrr(pred_doc_ids: list[str], gold_docs: list[str], k: int = 5) -> tuple[float, float]:
    if not gold_docs:
        return 0.0, 0.0
    seen = []
    for d in pred_doc_ids:
        if d not in seen:
            seen.append(d)
    top = seen[:k]
    recall = len(set(top) & set(gold_docs)) / len(set(gold_docs))
    mrr = 0.0
    for r, d in enumerate(top, 1):
        if d in gold_docs:
            mrr = 1.0 / r
            break
    return recall, mrr


def percentile(vals: list[float], p: float) -> float:
    if not vals:
        return 0.0
    s = sorted(vals)
    idx = min(len(s) - 1, int(round((p / 100.0) * (len(s) - 1))))
    return s[idx]


def compute_auroc(pos_scores: list[float], neg_scores: list[float]) -> float:
    if not pos_scores or not neg_scores:
        return 0.0
    wins = 0.0
    for ps in pos_scores:
        for ns in neg_scores:
            if ps > ns:
                wins += 1.0
            elif ps == ns:
                wins += 0.5
    return wins / (len(pos_scores) * len(neg_scores))


def eval_threshold(rows: list[dict], thr: float) -> dict:
    tp = fp = tn = fn = 0
    hard_fp = hard_total = pure_fp = pure_total = 0
    for r in rows:
        is_pos = r["label"] == 1
        pred_pos = r["top_score"] >= thr
        if is_pos and pred_pos:
            tp += 1
        elif is_pos and not pred_pos:
            fn += 1
        elif not is_pos and pred_pos:
            fp += 1
        else:
            tn += 1
        if r["type"] == "hard_ook":
            hard_total += 1
            if pred_pos:
                hard_fp += 1
        elif r["type"] == "out_of_kb":
            pure_total += 1
            if pred_pos:
                pure_fp += 1
    tpr = tp / max(tp + fn, 1)
    tnr = tn / max(tn + fp, 1)
    fpr = fp / max(tn + fp, 1)
    fnr = fn / max(tp + fn, 1)
    prec = tp / max(tp + fp, 1)
    f1 = 2 * prec * tpr / max(prec + tpr, 1e-12)
    bacc = 0.5 * (tpr + tnr)
    youden = tpr - fpr
    return {
        "threshold": round(thr, 3),
        "tp": tp, "fp": fp, "tn": tn, "fn": fn,
        "precision": round(prec * 100, 2),
        "recall_tpr": round(tpr * 100, 2),
        "refusal_acc_tnr": round(tnr * 100, 2),
        "fpr_far": round(fpr * 100, 2),
        "false_refusal_fnr": round(fnr * 100, 2),
        "hard_ook_far": round(hard_fp / max(hard_total, 1) * 100, 2),
        "pure_ook_far": round(pure_fp / max(pure_total, 1) * 100, 2),
        "f1": round(f1 * 100, 2),
        "balanced_acc": round(bacc * 100, 2),
        "youden_j": round(youden, 4),
    }


def _init_db() -> None:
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
                created_at REAL NOT NULL,
                top_score REAL DEFAULT 0.0,
                trace_json TEXT DEFAULT '[]',
                tools_json TEXT DEFAULT '[]',
                rewritten_query TEXT DEFAULT ''
            )
            """
        )
        cols = {row[1] for row in conn.execute("PRAGMA table_info(chat_logs)").fetchall()}
        for col, ddl in [
            ("top_score", "REAL DEFAULT 0.0"),
            ("trace_json", "TEXT DEFAULT '[]'"),
            ("tools_json", "TEXT DEFAULT '[]'"),
            ("rewritten_query", "TEXT DEFAULT ''"),
        ]:
            if col not in cols:
                conn.execute(f"ALTER TABLE chat_logs ADD COLUMN {col} {ddl}")
        conn.commit()


def main():
    t_start = time.perf_counter()
    chunks = load_corpus_chunks(CORPUS_DIR)
    doc_ids = sorted({c.doc_id for c in chunks})
    print(f"Loaded {len(doc_ids)} docs / {len(chunks)} chunks from {CORPUS_DIR}", flush=True)

    retriever = HybridRetriever()
    retriever.build_index(chunks)
    retriever.save(INDEX_DIR)
    reranker = CrossEncoderReranker()

    bench = json.loads(BENCH_V2.read_text(encoding="utf-8"))
    in_kb_all = [b for b in bench if b["type"] in ("single", "multihop", "tool")]
    print(f"Benchmark v2: {len(bench)} queries ({len(in_kb_all)} in-KB, {len(bench) - len(in_kb_all)} OOK)", flush=True)

    # 1. Four-way retrieval ablation across all 80 in-KB queries
    methods: dict[str, dict] = {}
    for name, fn in [
        ("BM25-only", lambda q: retriever.search_bm25(q, top_k=10)),
        ("Dense-only", lambda q: retriever.search_dense(q, top_k=10)),
        ("Hybrid+RRF", lambda q: retriever.search_hybrid_rrf(q, top_k=10)),
    ]:
        recs, mrrs, lats, s_recs, m_recs, t_recs = [], [], [], [], [], []
        for item in in_kb_all:
            t0 = time.perf_counter()
            res = fn(item["question"])
            lats.append((time.perf_counter() - t0) * 1000)
            r5, m5 = calc_recall_mrr([x["chunk"].doc_id for x in res], item["gold_docs"], k=5)
            recs.append(r5); mrrs.append(m5)
            if item["type"] == "single":
                s_recs.append(r5)
            elif item["type"] == "multihop":
                m_recs.append(r5)
            else:
                t_recs.append(r5)
        methods[name] = {
            "recall@5": round(statistics.mean(recs) * 100, 2),
            "single_recall@5": round(statistics.mean(s_recs) * 100, 2),
            "multihop_recall@5": round(statistics.mean(m_recs) * 100, 2),
            "tool_recall@5": round(statistics.mean(t_recs) * 100, 2),
            "mrr@5": round(statistics.mean(mrrs), 4),
            "refusal_acc": 0.0,
            "citation_rate": 0.0,
            "p50_ms": round(percentile(lats, 50), 1),
            "p95_ms": round(percentile(lats, 95), 1),
        }
        print(f"  {name:14s}: R@5={methods[name]['recall@5']}% MRR={methods[name]['mrr@5']:.4f} P50={methods[name]['p50_ms']}ms", flush=True)

    # 2. Full 160-query Hybrid+RRF+Rerank scoring for Zero-Leakage Calibration
    scored_rows: list[dict] = []
    rr_recs, rr_mrrs, rr_s, rr_m, rr_t, rr_lats = [], [], [], [], [], []
    for item in bench:
        t0 = time.perf_counter()
        cands = retriever.search_hybrid_rrf(item["question"], top_k=15)
        reranked = reranker.rerank(item["question"], cands, top_k=5)
        lat = (time.perf_counter() - t0) * 1000
        top_score = round(float(reranked[0]["rerank_score"]), 4) if reranked else 0.0
        is_pos = 1 if item["type"] in ("single", "multihop", "tool") else 0
        row = {
            "id": item["id"],
            "split": item["split"],
            "type": item["type"],
            "label": is_pos,
            "question": item["question"],
            "top_score": top_score,
            "top_doc": reranked[0]["chunk"].doc_id if reranked else "",
            "latency_ms": round(lat, 1),
            "tools": [],
        }
        if is_pos:
            r5, m5 = calc_recall_mrr([x["chunk"].doc_id for x in reranked], item["gold_docs"], k=5)
            row["recall@5"] = r5
            row["mrr@5"] = m5
            rr_recs.append(r5); rr_mrrs.append(m5); rr_lats.append(lat)
            if item["type"] == "single":
                rr_s.append(r5)
            elif item["type"] == "multihop":
                rr_m.append(r5)
            else:
                rr_t.append(r5)
        scored_rows.append(row)

    cal_rows = [r for r in scored_rows if r["split"] == "calibration"]
    test_rows = [r for r in scored_rows if r["split"] == "test"]

    # 3. Threshold sweep strictly on CALIBRATION set
    sweep = [eval_threshold(cal_rows, i / 100.0) for i in range(5, 96)]
    # Primary: max F1; tie-break: max balanced_acc; tie-break: closest to midpoint of max-F1 plateau
    best_f1 = max(s["f1"] for s in sweep)
    f1_plateau = [s for s in sweep if s["f1"] == best_f1]
    best_bacc = max(s["balanced_acc"] for s in f1_plateau)
    bacc_plateau = [s for s in f1_plateau if s["balanced_acc"] == best_bacc]
    # Center of optimal plateau maximizes generalization margin against distribution shift!
    best_cal = bacc_plateau[len(bacc_plateau) // 2]
    opt_thr = best_cal["threshold"]

    # Also record old threshold 0.35 on both splits for exact before/after comparison
    old_cal = eval_threshold(cal_rows, 0.35)
    old_test = eval_threshold(test_rows, 0.35)
    best_test = eval_threshold(test_rows, opt_thr)

    # Also mark refused field in scored_rows using opt_thr
    for r in scored_rows:
        r["refused"] = r["top_score"] < opt_thr

    # AUROC metrics
    cal_pos = [r["top_score"] for r in cal_rows if r["label"] == 1]
    cal_neg = [r["top_score"] for r in cal_rows if r["label"] == 0]
    cal_hard = [r["top_score"] for r in cal_rows if r["type"] == "hard_ook"]
    cal_pure = [r["top_score"] for r in cal_rows if r["type"] == "out_of_kb"]

    test_pos = [r["top_score"] for r in test_rows if r["label"] == 1]
    test_neg = [r["top_score"] for r in test_rows if r["label"] == 0]
    test_hard = [r["top_score"] for r in test_rows if r["type"] == "hard_ook"]
    test_pure = [r["top_score"] for r in test_rows if r["type"] == "out_of_kb"]

    auroc_stats = {
        "cal_all_auroc": round(compute_auroc(cal_pos, cal_neg), 4),
        "cal_hard_auroc": round(compute_auroc(cal_pos, cal_hard), 4),
        "test_all_auroc": round(compute_auroc(test_pos, test_neg), 4),
        "test_hard_auroc": round(compute_auroc(test_pos, test_hard), 4),
    }
    print(f"CALIBRATED opt_thr={opt_thr:.2f} | Cal F1={best_cal['f1']}% BAcc={best_cal['balanced_acc']}% | Test F1={best_test['f1']}% RefusalAcc={best_test['refusal_acc_tnr']}% FAR={best_test['fpr_far']}% FRR={best_test['false_refusal_fnr']}%", flush=True)
    print(f"OLD thr=0.35        | Cal F1={old_cal['f1']}% FAR={old_cal['fpr_far']}% | Test F1={old_test['f1']}% FAR={old_test['fpr_far']}% FRR={old_test['false_refusal_fnr']}%", flush=True)
    print(f"AUROC: {auroc_stats}", flush=True)

    # 4. Run 32 live end-to-end dialogues through AgenticRAGPipeline (with calibrated opt_thr!)
    #    Selected across held-out TEST split: 10 single + 8 multihop + 6 tool + 4 hard_ook + 4 out_of_kb
    test_by_type = {
        t: [x for x in bench if x["split"] == "test" and x["type"] == t]
        for t in ("single", "multihop", "tool", "hard_ook", "out_of_kb")
    }
    live_sample = (
        test_by_type["single"][:10]
        + test_by_type["multihop"][:8]
        + test_by_type["tool"][:6]
        + test_by_type["hard_ook"][:4]
        + test_by_type["out_of_kb"][:4]
    )
    print(f"Running {len(live_sample)} live end-to-end LLM dialogues on calibrated thr={opt_thr:.2f}...", flush=True)
    agent = AgenticRAGPipeline(retriever=retriever, reranker=reranker, min_relevance=opt_thr)
    _init_db()

    live_lats = []
    live_in_ok = live_in_tot = live_cite = live_ook_ok = live_ook_tot = 0
    live_tool_ok = live_tool_tot = 0
    live_results = []
    for item in live_sample:
        out = agent.run(item["question"], generate_answer=True)
        live_lats.append(out["latency_ms"])
        is_in = item["type"] in ("single", "multihop", "tool")
        if is_in:
            live_in_tot += 1
            if not out["refused"]:
                live_in_ok += 1
                if "[" in out["answer"] and "]" in out["answer"]:
                    live_cite += 1
            if item["type"] == "tool":
                live_tool_tot += 1
                if any(t.get("ok") and t.get("tool") in ("lookup_runbook_code", "calculate_sla_budget") for t in out["tool_traces"]):
                    live_tool_ok += 1
        else:
            live_ook_tot += 1
            if out["refused"]:
                live_ook_ok += 1

        # Save to SQLite chat_logs for user inspection & hot-cache warmup
        q_hash = hashlib.sha256(item["question"].strip().encode("utf-8")).hexdigest()[:24]
        with sqlite3.connect(str(DB_PATH)) as conn:
            conn.execute(
                """
                INSERT INTO chat_logs
                    (query_hash, query, answer, citations_json, refused, latency_ms, created_at,
                     top_score, trace_json, tools_json, rewritten_query)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    q_hash, item["question"], out["answer"],
                    json.dumps(out["citations"], ensure_ascii=False),
                    int(out["refused"]), float(out["latency_ms"]), time.time(),
                    float(out["top_rerank_score"]),
                    json.dumps(out["agent_trace"], ensure_ascii=False),
                    json.dumps(out["tool_traces"], ensure_ascii=False),
                    out["rewritten_query"],
                ),
            )
            conn.commit()
        live_results.append({
            "id": item["id"],
            "type": item["type"],
            "top_score": out["top_rerank_score"],
            "refused": out["refused"],
            "latency_ms": out["latency_ms"],
            "tools": [t["tool"] for t in out["tool_traces"] if t.get("ok")],
        })
        # Also attach live tool trace back to scored_rows
        for sr in scored_rows:
            if sr["id"] == item["id"]:
                sr["tools"] = out["tool_traces"]
        print(f"  [LIVE #{item['id']:03d}] {item['type']:9s} score={out['top_rerank_score']:.3f} refused={out['refused']} tools={[t['tool'] for t in out['tool_traces'] if t.get('ok')]} {out['latency_ms']:.0f}ms", flush=True)

    # 5. Summary Agentic row (retrieval metrics over all 80 in-KB + held-out test refusal metrics + live E2E metrics)
    methods["Hybrid+RRF+Rerank+Agentic"] = {
        "recall@5": round(statistics.mean(rr_recs) * 100, 2),
        "single_recall@5": round(statistics.mean(rr_s) * 100, 2),
        "multihop_recall@5": round(statistics.mean(rr_m) * 100, 2),
        "tool_recall@5": round(statistics.mean(rr_t) * 100, 2),
        "mrr@5": round(statistics.mean(rr_mrrs), 4),
        "refusal_acc": best_test["refusal_acc_tnr"],
        "false_refusal_rate": best_test["false_refusal_fnr"],
        "hard_ook_far": best_test["hard_ook_far"],
        "pure_ook_far": best_test["pure_ook_far"],
        "citation_rate": round(live_cite / max(live_in_ok, 1) * 100, 2),
        "tool_acc": round(live_tool_ok / max(live_tool_tot, 1) * 100, 2),
        "p50_ms": round(percentile(live_lats, 50), 1),
        "p95_ms": round(percentile(live_lats, 95), 1),
        "rerank_p50_ms": round(percentile(rr_lats, 50), 1),
        "retrieval_only_note": "Full pipeline P50/P95 measured on 32 live qwen3.6:27b dialogues",
    }

    report = {
        "version": "v2",
        "docs": len(doc_ids),
        "chunks": len(chunks),
        "benchmark_total": len(bench),
        "calibration_size": len(cal_rows),
        "test_size": len(test_rows),
        "calibrated_threshold": opt_thr,
        "previous_threshold": 0.35,
        "calibration_metrics": best_cal,
        "test_metrics": best_test,
        "comparison_old_035": {"calibration": old_cal, "test": old_test},
        "auroc": auroc_stats,
        "threshold_sweep": sweep,
        "live_dialogue_summary": {
            "total": len(live_sample),
            "in_kb_answered": f"{live_in_ok}/{live_in_tot}",
            "ook_refused": f"{live_ook_ok}/{live_ook_tot}",
            "citation_rate": round(live_cite / max(live_in_ok, 1) * 100, 2),
            "tool_acc": round(live_tool_ok / max(live_tool_tot, 1) * 100, 2),
            "p50_ms": round(percentile(live_lats, 50), 1),
            "p95_ms": round(percentile(live_lats, 95), 1),
            "results": live_results,
        },
        "score_summary": {
            "in_kb_min": round(min(cal_pos + test_pos), 4),
            "in_kb_median": round(statistics.median(cal_pos + test_pos), 4),
            "in_kb_max": round(max(cal_pos + test_pos), 4),
            "hard_ook_min": round(min(cal_hard + test_hard), 4),
            "hard_ook_median": round(statistics.median(cal_hard + test_hard), 4),
            "hard_ook_max": round(max(cal_hard + test_hard), 4),
            "pure_ook_min": round(min(cal_pure + test_pure), 4),
            "pure_ook_median": round(statistics.median(cal_pure + test_pure), 4),
            "pure_ook_max": round(max(cal_pure + test_pure), 4),
        },
        "methods": methods,
        "detailed": scored_rows,
        "elapsed_sec": round(time.perf_counter() - t_start, 1),
    }

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    (REPORTS_DIR / "ablation_results.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    # Save Markdown evaluation report
    md = [
        "# `enterprise-agentic-rag` v2 扩容与零泄露阈值标定报告",
        "",
        f"- **语料规模**：**{len(doc_ids)}** 篇研发/SRE/AI 中文 Markdown 文档，共 **{len(chunks)}** 个 Chunk",
        f"- **评测集**：**{len(bench)}** 道分层标注题（严格隔离：**Calibration 80 题** + **Held-out Test 80 题**）",
        "  - 每份划分含：20 单文档 + 12 跨文档多跳 + 8 错误码/工具 + **20 困难近域干扰（库外技术题）** + 20 纯域外无关题",
        f"- **最优标定阈值**：`RERANK_MIN_SIGMOID = {opt_thr:.2f}`（原默认 `0.35`）",
        f"- **AUROC**：Test 全域外 `{auroc_stats['test_all_auroc']}` ｜ Test 困难近域 `{auroc_stats['test_hard_auroc']}`",
        "",
        "## 一、四路检索消融对比（80 道域内题）",
        "",
        "| 方案 | Recall@5 (%) | 单跳 | 多跳 | 工具 | MRR@5 | P50 (ms) |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for k in ["BM25-only", "Dense-only", "Hybrid+RRF", "Hybrid+RRF+Rerank+Agentic"]:
        m = methods[k]
        md.append(f"| {k} | **{m['recall@5']}** | {m['single_recall@5']} | {m['multihop_recall@5']} | {m['tool_recall@5']} | {m['mrr@5']:.4f} | {m.get('rerank_p50_ms', m['p50_ms'])} |")
    md += [
        "",
        "## 二、零泄露阈值标定前后对比（Held-out Test 80 题）",
        "",
        "| 阈值 | F1 (%) | 平衡准确率 (%) | 拒答准确率 TNR (%) | 域内误拒率 FNR (%) | 困难近域误放 FAR (%) | 纯域外误放 FAR (%) |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
        f"| 旧默认 `0.35` | {old_test['f1']} | {old_test['balanced_acc']} | {old_test['refusal_acc_tnr']} | {old_test['false_refusal_fnr']} | {old_test['hard_ook_far']} | {old_test['pure_ook_far']} |",
        f"| **新标定 `{opt_thr:.2f}`** | **{best_test['f1']}** | **{best_test['balanced_acc']}** | **{best_test['refusal_acc_tnr']}** | **{best_test['false_refusal_fnr']}** | **{best_test['hard_ook_far']}** | **{best_test['pure_ook_far']}** |",
        "",
        "## 三、32 轮真实端到端 LLM 对话评测（`qwen3.6:27b-mtp-q4_K_M`）",
        f"- 域内正常作答：`{live_in_ok}/{live_in_tot}`",
        f"- 域外成功拒答：`{live_ook_ok}/{live_ook_tot}`",
        f"- 引用标注率：`{round(live_cite / max(live_in_ok, 1) * 100, 2)}%`",
        f"- 工具调用成功率：`{round(live_tool_ok / max(live_tool_tot, 1) * 100, 2)}%`",
        f"- 端到端延迟：P50 `{round(percentile(live_lats, 50), 1)} ms` ｜ P95 `{round(percentile(live_lats, 95), 1)} ms`",
    ]
    (REPORTS_DIR / "EVAL_REPORT.md").write_text("\n".join(md), encoding="utf-8")
    print(f"DONE in {report['elapsed_sec']}s! Report written to reports/ablation_results.json & EVAL_REPORT.md", flush=True)


if __name__ == "__main__":
    main()
