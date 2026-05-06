import logging

from fastapi import APIRouter, Depends, HTTPException

from app.config import settings
from app.core.rag_trace import RAGTrace
from app.api.dependencies import get_retrieval_service
from app.models.qa import SearchRequest, SearchResponse, SearchResultItem
from app.services.retrieval_service import RetrievalService

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/search", response_model=SearchResponse)
async def search(
    request: SearchRequest,
    retrieval: RetrievalService = Depends(get_retrieval_service),
):
    """纯检索 (无 LLM 生成): 支持 hybrid / vector / graph 三种模式"""
    if not request.query.strip():
        raise HTTPException(status_code=400, detail="查询不能为空")

    trace = RAGTrace("search", enabled=settings.rag_trace_enabled, attributes={"query": request.query, "mode": request.mode})
    try:
        if request.mode == "vector":
            with trace.span("vector_search", top_k=request.top_k):
                results = await retrieval.vector_search(request.query, top_k=request.top_k)
        elif request.mode == "graph":
            with trace.span("graph_search", top_k=request.top_k):
                results = await retrieval.graph_search(request.query, top_k=request.top_k)
        else:
            results = await retrieval.hybrid_search(
                request.query,
                top_k_vector=request.top_k,
                top_k_graph=request.top_k,
                use_rewrite=request.use_rewrite,
                use_rerank=request.use_rerank,
                trace=trace,
            )

        items = [
            SearchResultItem(
                id=r.id,
                text=r.text,
                score=r.score,
                source=r.source,
                metadata=r.metadata,
            )
            for r in results
        ]
        trace.finish(result_count=len(items))
        return SearchResponse(
            results=items,
            total=len(items),
            trace_id=trace.trace_id,
            rewritten_queries=trace.attributes.get("query_variants", [request.query]),
        )
    except Exception:
        logger.exception("检索失败")
        raise HTTPException(status_code=500, detail="检索失败，请稍后重试")
