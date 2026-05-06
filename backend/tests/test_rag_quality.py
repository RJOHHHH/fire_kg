from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.config import settings
from app.core.rag_trace import RAGTrace
from app.core.vector_store import SearchResult
from app.evaluation.rag_metrics import EvalCase, score_answer_case, score_retrieval_case, summarize_scores
from app.models.qa import AnswerResult, Source
from app.services.reranker_service import RerankerService
from app.services.retrieval_service import RetrievalService


@pytest.mark.asyncio
async def test_heuristic_reranker_promotes_term_overlap():
    reranker = RerankerService("heuristic")
    results = [
        SimpleNamespace(id="low", text="普通说明", score=0.8, source="vector", metadata={}),
        SimpleNamespace(id="high", text="液化石油气 爆炸 明火 电火花", score=0.5, source="vector", metadata={}),
    ]

    ranked = await reranker.rerank("液化石油气爆炸常见引火源", results)

    assert ranked[0].id == "high"
    assert ranked[0].metadata["rerank_model"] == "heuristic"
    assert "pre_rerank_score" in ranked[0].metadata


@pytest.mark.asyncio
async def test_hybrid_search_uses_query_rewrite_and_rerank():
    old_max_queries = settings.rag_query_rewrite_max_queries
    old_top_n = settings.rag_rerank_top_n
    settings.rag_query_rewrite_max_queries = 2
    settings.rag_rerank_top_n = 5

    embedding = AsyncMock()
    embedding.embed_query.side_effect = lambda query: [1.0] if query == "液化石油气引火源" else [2.0]

    vector = AsyncMock()

    async def search(vector_value, top_k=5, doc_ids=None):
        if vector_value == [1.0]:
            return [SearchResult(id="a", text="原始召回", score=0.9, metadata={"doc_id": "doc-a"})]
        return [SearchResult(id="b", text="液化石油气 明火 召回", score=0.6, metadata={"doc_id": "doc-b"})]

    vector.search.side_effect = search
    graph = AsyncMock()
    graph.search_entities.return_value = []
    llm = AsyncMock()
    llm.rewrite_query.return_value = ["液化石油气 明火"]

    service = RetrievalService(
        embedding=embedding,
        vector_store=vector,
        graph=graph,
        llm=llm,
        reranker=RerankerService("heuristic"),
    )
    trace = RAGTrace("test", enabled=True)

    try:
        results = await service.hybrid_search(
                "液化石油气引火源",
            top_k_vector=1,
            top_k_graph=0,
            trace=trace,
        )
    finally:
        settings.rag_query_rewrite_max_queries = old_max_queries
        settings.rag_rerank_top_n = old_top_n

    assert [item.id for item in results] == ["b", "a"]
    assert trace.attributes["query_variants"] == ["液化石油气引火源", "液化石油气 明火"]
    assert llm.rewrite_query.await_count == 1
    assert embedding.embed_query.await_count == 2


def test_retrieval_eval_metrics_score_and_summary():
    case = EvalCase(
        id="case-1",
        question="液化石油气爆炸引火源",
        expected_terms=["液化石油气", "明火"],
        expected_doc_ids=["doc-1"],
    )
    results = [
        SimpleNamespace(text="液化石油气泄漏后遇明火发生爆炸", metadata={"doc_id": "doc-1"}),
        SimpleNamespace(text="其他内容", metadata={"doc_id": "doc-2"}),
    ]

    score = score_retrieval_case(case, results, top_k=2)
    summary = summarize_scores([score])

    assert score["passed"] is True
    assert score["term_recall"] == 1.0
    assert score["doc_recall"] == 1.0
    assert summary["pass_rate"] == 1.0


def test_answer_eval_metrics_score_citations_and_sources():
    case = EvalCase(
        id="qa-1",
        question="液化石油气爆炸引火源",
        expected_terms=["液化石油气", "明火"],
        expected_answer_terms=["明火"],
        expected_doc_ids=["doc-1"],
    )
    answer = AnswerResult(
        answer="常见引火源包括明火和电火花。[1]\n\n### 参考来源\n- [1] doc / chunk 0",
        sources=[
            Source(
                doc_id="doc-1",
                filename="doc",
                chunk_text="液化石油气泄漏后遇明火发生爆炸",
                score=0.9,
            )
        ],
    )

    score = score_answer_case(case, answer)
    summary = summarize_scores([score])

    assert score["passed"] is True
    assert score["answer_term_recall"] == 1.0
    assert score["source_term_recall"] == 1.0
    assert score["citation_coverage"] == 1.0
    assert summary["avg_answer_term_recall"] == 1.0
