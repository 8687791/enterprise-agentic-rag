"""Hybrid Retriever combining jieba-tokenized BM25, FAISS dense embeddings, and RRF fusion."""
from __future__ import annotations

import json
import pickle
import re
from pathlib import Path
from typing import Any

import faiss
import jieba
import numpy as np
from rank_bm25 import BM25Okapi
from sentence_transformers import SentenceTransformer

from src.chunker import Chunk
from src.config import BM25_TOP_K, DENSE_TOP_K, EMBED_MODEL, RRF_K, RRF_TOP_K

STOPWORDS = frozenset({"的", "了", "在", "是", "我", "有", "和", "就", "不", "人", "都", "一", "一个", "上", "也", "很", "到", "说", "要", "去", "你", "会", "着", "没有", "看", "好", "自己", "这", "怎么", "什么", "如何", "请问"})


def tokenize_zh(text: str) -> list[str]:
    text = text.lower()
    raw_tokens = jieba.lcut(text)
    tokens: list[str] = []
    for tok in raw_tokens:
        t = tok.strip()
        if not t or t in STOPWORDS:
            continue
        if re.match(r"^[a-z0-9_.\-/]+$", t) or re.search(r"[\u4e00-\u9fff]", t):
            tokens.append(t)
    return tokens


class HybridRetriever:
    def __init__(self, embed_model_name: str = EMBED_MODEL, device: str | None = None):
        self.embed_model_name = embed_model_name
        self.device = device
        self._embedder: SentenceTransformer | None = None
        self.chunks: list[Chunk] = []
        self.bm25: BM25Okapi | None = None
        self.faiss_index: faiss.Index | None = None
        self.embeddings: np.ndarray | None = None

    @property
    def embedder(self) -> SentenceTransformer:
        if self._embedder is None:
            kwargs = {}
            if self.device:
                kwargs["device"] = self.device
            self._embedder = SentenceTransformer(self.embed_model_name, **kwargs)
        return self._embedder

    def build_index(self, chunks: list[Chunk]) -> None:
        self.chunks = list(chunks)
        texts = [c.retrieval_text for c in self.chunks]

        # Sparse BM25 index
        tokenized = [tokenize_zh(t) for t in texts]
        self.bm25 = BM25Okapi(tokenized)

        # Dense FAISS cosine index (L2-normalized inner product)
        # BGE models perform best with short query prefix only on queries, raw passages on docs
        vecs = self.embedder.encode(
            texts,
            batch_size=32,
            show_progress_bar=False,
            normalize_embeddings=True,
        )
        vecs = np.asarray(vecs, dtype=np.float32)
        self.embeddings = vecs
        dim = vecs.shape[1]
        self.faiss_index = faiss.IndexFlatIP(dim)
        self.faiss_index.add(vecs)

    def add_chunks(self, new_chunks: list[Chunk]) -> int:
        if not new_chunks:
            return 0
        self.chunks.extend(new_chunks)
        self.build_index(self.chunks)
        return len(new_chunks)

    def save(self, index_dir: Path) -> None:
        index_dir.mkdir(parents=True, exist_ok=True)
        with open(index_dir / "chunks.json", "w", encoding="utf-8") as f:
            json.dump([c.to_dict() for c in self.chunks], f, ensure_ascii=False, indent=2)
        with open(index_dir / "bm25.pkl", "wb") as f:
            pickle.dump(self.bm25, f)
        if self.faiss_index is not None:
            faiss.write_index(self.faiss_index, str(index_dir / "dense.faiss"))

    def load(self, index_dir: Path) -> None:
        with open(index_dir / "chunks.json", "r", encoding="utf-8") as f:
            raw = json.load(f)
        self.chunks = [Chunk(**item) for item in raw]
        with open(index_dir / "bm25.pkl", "rb") as f:
            self.bm25 = pickle.load(f)
        self.faiss_index = faiss.read_index(str(index_dir / "dense.faiss"))

    def search_bm25(self, query: str, top_k: int = BM25_TOP_K) -> list[dict[str, Any]]:
        assert self.bm25 is not None, "Index not built"
        q_tokens = tokenize_zh(query)
        scores = self.bm25.get_scores(q_tokens)
        top_idx = np.argsort(scores)[::-1][:top_k]
        results = []
        for rank, idx in enumerate(top_idx, 1):
            results.append(
                {
                    "chunk": self.chunks[int(idx)],
                    "score": float(scores[int(idx)]),
                    "rank": rank,
                    "source": "bm25",
                }
            )
        return results

    def search_dense(self, query: str, top_k: int = DENSE_TOP_K) -> list[dict[str, Any]]:
        assert self.faiss_index is not None, "Index not built"
        prefix = "为这个句子生成表示以用于检索相关文章：" if "bge" in self.embed_model_name.lower() else ""
        q_vec = self.embedder.encode(
            [prefix + query],
            show_progress_bar=False,
            normalize_embeddings=True,
        )
        q_vec = np.asarray(q_vec, dtype=np.float32)
        scores, indices = self.faiss_index.search(q_vec, min(top_k, len(self.chunks)))
        results = []
        for rank, (score, idx) in enumerate(zip(scores[0], indices[0]), 1):
            if idx < 0:
                continue
            results.append(
                {
                    "chunk": self.chunks[int(idx)],
                    "score": float(score),
                    "rank": rank,
                    "source": "dense",
                }
            )
        return results

    def search_hybrid_rrf(
        self,
        query: str,
        bm25_k: int = BM25_TOP_K,
        dense_k: int = DENSE_TOP_K,
        rrf_k: int = RRF_K,
        top_k: int = RRF_TOP_K,
    ) -> list[dict[str, Any]]:
        bm25_res = self.search_bm25(query, top_k=bm25_k)
        dense_res = self.search_dense(query, top_k=dense_k)

        fused: dict[str, dict[str, Any]] = {}
        for item in bm25_res:
            cid = item["chunk"].chunk_id
            entry = fused.setdefault(
                cid,
                {"chunk": item["chunk"], "rrf_score": 0.0, "bm25_rank": None, "dense_rank": None, "bm25_score": 0.0, "dense_score": 0.0},
            )
            entry["rrf_score"] += 1.0 / (rrf_k + item["rank"])
            entry["bm25_rank"] = item["rank"]
            entry["bm25_score"] = item["score"]

        for item in dense_res:
            cid = item["chunk"].chunk_id
            entry = fused.setdefault(
                cid,
                {"chunk": item["chunk"], "rrf_score": 0.0, "bm25_rank": None, "dense_rank": None, "bm25_score": 0.0, "dense_score": 0.0},
            )
            entry["rrf_score"] += 1.0 / (rrf_k + item["rank"])
            entry["dense_rank"] = item["rank"]
            entry["dense_score"] = item["score"]

        ranked = sorted(fused.values(), key=lambda x: x["rrf_score"], reverse=True)[:top_k]
        for r, item in enumerate(ranked, 1):
            item["score"] = item["rrf_score"]
            item["rank"] = r
            item["source"] = "hybrid_rrf"
        return ranked
