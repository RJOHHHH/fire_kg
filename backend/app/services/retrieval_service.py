import logging
from app.config import settings
from app.core.rag_trace import RAGTrace
from app.core.vector_store import SearchResult
from app.services.embedding_service import EmbeddingService
from app.services.vector_store_service import VectorStoreService
from app.services.graph_service import GraphService
from app.services.llm_service import LLMService
from app.services.reranker_service import RerankerService

logger = logging.getLogger(__name__)


class RetrievalResult:
    def __init__(self, id: str, text: str, score: float, source: str, metadata: dict | None = None):
        self.id = id
        self.text = text
        self.score = score
        self.source = source  # vector | graph
        self.metadata = metadata or {}


class RetrievalService:
    """混合检索: 向量检索 + 图谱检索 → RRF 融合排序"""

    def __init__(
        self,
        embedding: EmbeddingService,
        vector_store: VectorStoreService,
        graph: GraphService,
        llm: LLMService | None = None,
        reranker: RerankerService | None = None,
    ):
        self._embedding = embedding
        self._vector = vector_store
        self._graph = graph
        self._llm = llm
        self._reranker = reranker

    async def hybrid_search(
        self,
        query: str,
        top_k_vector: int = 5,
        top_k_graph: int = 5,
        fusion_strategy: str = "rrf",
        use_rewrite: bool | None = None,
        use_rerank: bool | None = None,
        trace: RAGTrace | None = None,
    ) -> list[RetrievalResult]:
        trace = trace or RAGTrace("retrieval", enabled=settings.rag_trace_enabled, attributes={"query": query})
        rewrite_enabled = settings.rag_query_rewrite_enabled if use_rewrite is None else use_rewrite
        rerank_enabled = settings.rag_rerank_enabled if use_rerank is None else use_rerank

        with trace.span("query_rewrite", enabled=rewrite_enabled):
            query_variants = await self._build_query_variants(query, rewrite_enabled)
        trace.set_attribute("query_variants", query_variants)

        vector_results: list[SearchResult] = []
        graph_results: list[dict] = []

        for variant in query_variants:
            with trace.span("vector_search", query=variant, top_k=top_k_vector):
                query_embedding = await self._embedding.embed_query(variant)
                variant_vector_results = await self._vector.search(query_embedding, top_k=top_k_vector)
                for item in variant_vector_results:
                    meta = dict(item.metadata or {})
                    meta.setdefault("query_variant", variant)
                    item.metadata = meta
                vector_results.extend(variant_vector_results)

            with trace.span("graph_search", query=variant, top_k=top_k_graph):
                variant_graph_results = await self._search_graph(variant, top_k_graph)
                for item in variant_graph_results:
                    item.setdefault("metadata", {})["query_variant"] = variant
                graph_results.extend(variant_graph_results)

        with trace.span("fusion", strategy=fusion_strategy, vector_count=len(vector_results), graph_count=len(graph_results)):
            if fusion_strategy == "rrf":
                merged = self._rrf_fusion(vector_results, graph_results)
            else:
                merged = [
                    {"id": r.id, "text": r.text, "score": r.score, "source": "vector", "metadata": r.metadata}
                    for r in vector_results
                ]

        results = [
            RetrievalResult(
                id=item["id"],
                text=item.get("text", ""),
                score=item.get("score", 0.0),
                source=item.get("source", "vector"),
                metadata=item.get("metadata", {}),
            )
            for item in merged
        ]

        if rerank_enabled and self._reranker is not None:
            with trace.span("rerank", model=settings.rag_rerank_model, candidate_count=len(results)):
                results = await self._reranker.rerank(
                    query=query,
                    results=results,
                    top_n=settings.rag_rerank_top_n,
                )
        trace.set_attribute("retrieval_result_count", len(results))
        return results

    async def _build_query_variants(self, query: str, rewrite_enabled: bool) -> list[str]:
        variants = [query]
        if rewrite_enabled and self._llm is not None:
            try:
                rewrites = await self._llm.rewrite_query(
                    query,
                    max_queries=max(1, settings.rag_query_rewrite_max_queries),
                )
                for item in rewrites:
                    if item and item not in variants:
                        variants.append(item)
            except Exception as e:
                logger.warning("查询改写失败，使用原始 query: %s", e)
        return variants[: max(1, settings.rag_query_rewrite_max_queries)]

    async def vector_search(self, query: str, top_k: int = 10) -> list[RetrievalResult]:
        query_embedding = await self._embedding.embed_query(query)
        results = await self._vector.search(query_embedding, top_k=top_k)
        return [
            RetrievalResult(
                id=r.id, text=r.text, score=r.score,
                source="vector", metadata={**r.metadata, "query_variant": query},
            )
            for r in results
        ]

    async def graph_search(self, query: str, top_k: int = 10) -> list[RetrievalResult]:
        results = await self._search_graph(query, top_k)
        return [
            RetrievalResult(
                id=r["id"], text=r.get("text", ""), score=r.get("score", 0.0),
                source="graph", metadata={**r.get("metadata", {}), "query_variant": query},
            )
            for r in results
        ]

    async def _search_graph(self, query: str, top_k: int) -> list[dict]:
        """图谱检索: 匹配实体 → 返回关联的文本片段"""
        if top_k <= 0:
            return []
        entities = await self._graph.search_entities(query)
        results: list[dict] = []
        for ent in entities[:top_k]:
            name = ent.get("properties", {}).get("name", "")
            desc = ent.get("properties", {}).get("description", "")
            source_doc_ids = ent.get("properties", {}).get("source_doc_ids", [])
            doc_id = source_doc_ids[0] if source_doc_ids else ent.get("id", "")
            results.append({
                "id": ent.get("id", ""),
                "text": f"[{ent.get('label', '')}] {name}: {desc}",
                "score": 0.9,
                "source": "graph",
                "metadata": {
                    "entity_type": ent.get("label", ""),
                    "name": name,
                    "doc_id": doc_id,
                    "source_doc_ids": source_doc_ids,
                },
            })
        return results


    def _rrf_fusion(
        self,
        vector_results: list[SearchResult],
        graph_results: list[dict],
        k: int = 60,
    ) -> list[dict]:
        """Reciprocal Rank Fusion"""
        scores: dict[str, float] = {}
        meta_map: dict[str, dict] = {}

        for rank, r in enumerate(vector_results):
            rrf_score = 1.0 / (k + rank + 1)
            scores[r.id] = scores.get(r.id, 0) + rrf_score
            meta_map[r.id] = {"text": r.text, "score": r.score, "source": "vector", "metadata": r.metadata}

        for rank, r in enumerate(graph_results):
            rid = r["id"]
            rrf_score = 1.0 / (k + rank + 1)
            scores[rid] = scores.get(rid, 0) + rrf_score
            if rid not in meta_map:
                meta_map[rid] = {"text": r.get("text", ""), "score": r.get("score", 0), "source": "graph",
                                 "metadata": r.get("metadata", {})}

        sorted_ids = sorted(scores, key=scores.get, reverse=True)
        return [{"id": rid, **meta_map.get(rid, {})} for rid in sorted_ids]
