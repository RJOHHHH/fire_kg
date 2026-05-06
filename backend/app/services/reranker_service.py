"""RAG reranking service.

Default mode is a deterministic heuristic reranker so the app works offline.
Set RAG_RERANK_MODEL to a sentence-transformers CrossEncoder model name to use
a model-based reranker when the model is available.
"""

from __future__ import annotations

import asyncio
import logging
import math
import re
from typing import Any

logger = logging.getLogger(__name__)


def _tokenize(text: str) -> set[str]:
    text = text.lower()
    latin = re.findall(r"[a-z0-9]+", text)
    chinese = re.findall(r"[\u4e00-\u9fff]", text)
    phrases = re.findall(r"[\u4e00-\u9fff]{2,}", text)
    return set(latin + chinese + phrases)


def _normal_score(score: float) -> float:
    if math.isnan(score) or math.isinf(score):
        return 0.0
    if 0.0 <= score <= 1.0:
        return score
    return 1.0 / (1.0 + abs(score))


class RerankerService:
    def __init__(self, model_name: str = "heuristic"):
        self._model_name = model_name.strip() or "heuristic"
        self._cross_encoder = None
        self._model_failed = False

    async def rerank(self, query: str, results: list[Any], top_n: int | None = None) -> list[Any]:
        if not results:
            return []
        if self._model_name != "heuristic" and not self._model_failed:
            try:
                return await self._rerank_with_cross_encoder(query, results, top_n)
            except Exception as e:
                self._model_failed = True
                logger.warning("模型重排序失败，回退到 heuristic: %s", e)
        return self._rerank_heuristic(query, results, top_n)

    async def _rerank_with_cross_encoder(self, query: str, results: list[Any], top_n: int | None) -> list[Any]:
        if self._cross_encoder is None:
            from sentence_transformers import CrossEncoder
            self._cross_encoder = await asyncio.to_thread(CrossEncoder, self._model_name)

        pairs = [(query, getattr(item, "text", "")) for item in results]
        scores = await asyncio.to_thread(self._cross_encoder.predict, pairs)
        for item, score in zip(results, scores):
            metadata = dict(getattr(item, "metadata", {}) or {})
            metadata["pre_rerank_score"] = getattr(item, "score", 0.0)
            metadata["rerank_score"] = float(score)
            metadata["rerank_model"] = self._model_name
            item.metadata = metadata
            item.score = float(score)
        ranked = sorted(results, key=lambda item: item.score, reverse=True)
        return ranked[:top_n] if top_n else ranked

    def _rerank_heuristic(self, query: str, results: list[Any], top_n: int | None) -> list[Any]:
        query_terms = _tokenize(query)
        ranked = []
        for idx, item in enumerate(results):
            text = getattr(item, "text", "")
            text_terms = _tokenize(text)
            overlap = len(query_terms & text_terms) / max(len(query_terms), 1)
            phrase_hits = sum(1 for term in query_terms if len(term) >= 2 and term in text.lower())
            phrase_score = min(phrase_hits / max(len(query_terms), 1), 1.0)
            source = getattr(item, "source", "")
            source_boost = 0.03 if source == "vector" else 0.02 if source == "graph" else 0.0
            base_score = _normal_score(float(getattr(item, "score", 0.0) or 0.0))
            rerank_score = (0.35 * base_score) + (0.45 * overlap) + (0.17 * phrase_score) + source_boost
            metadata = dict(getattr(item, "metadata", {}) or {})
            metadata["pre_rerank_score"] = getattr(item, "score", 0.0)
            metadata["rerank_score"] = round(rerank_score, 6)
            metadata["rerank_model"] = "heuristic"
            item.metadata = metadata
            item.score = rerank_score
            ranked.append((idx, item))
        ranked.sort(key=lambda pair: (pair[1].score, -pair[0]), reverse=True)
        items = [item for _, item in ranked]
        return items[:top_n] if top_n else items
