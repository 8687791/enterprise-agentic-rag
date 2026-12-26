"""Cross-Encoder Reranker using BAAI/bge-reranker-base."""
from __future__ import annotations

import math
from typing import Any

import torch
from sentence_transformers import CrossEncoder

from src.config import RERANK_MODEL, RERANK_TOP_K


def _sigmoid(x: float) -> float:
    if x >= 0:
        z = math.exp(-min(x, 50.0))
        return 1.0 / (1.0 + z)
    z = math.exp(max(x, -50.0))
    return z / (1.0 + z)


class CrossEncoderReranker:
    def __init__(self, model_name: str = RERANK_MODEL, device: str | None = None):
        self.model_name = model_name
        self.device = device
        self._model: CrossEncoder | None = None

    @property
    def model(self) -> CrossEncoder:
        if self._model is None:
            kwargs = {}
            if self.device:
                kwargs["device"] = self.device
            self._model = CrossEncoder(self.model_name, activation_fn=torch.nn.Identity(), **kwargs)
        return self._model

    def rerank(
        self, query: str, candidates: list[dict[str, Any]], top_k: int = RERANK_TOP_K
    ) -> list[dict[str, Any]]:
        if not candidates:
            return []
        pairs = [(query, c["chunk"].retrieval_text) for c in candidates]
        raw_scores = self.model.predict(pairs, show_progress_bar=False)
        enriched = []
        for item, raw in zip(candidates, raw_scores):
            raw_f = float(raw)
            sig = _sigmoid(raw_f)
            new_item = dict(item)
            new_item["rerank_raw"] = raw_f
            new_item["rerank_score"] = sig
            new_item["score"] = sig
            new_item["source"] = "hybrid_rrf_rerank"
            enriched.append(new_item)
        enriched.sort(key=lambda x: x["rerank_raw"], reverse=True)
        for r, item in enumerate(enriched[:top_k], 1):
            item["rank"] = r
        return enriched[:top_k]
