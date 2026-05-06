import logging

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import PlainTextResponse

from app.api.dependencies import get_qa_history_store, get_qa_service
from app.core.qa_history_store import QAHistoryStore
from app.models.qa import QAHistoryListResponse, QAHistoryRecord, QARequest, AnswerResult
from app.services.qa_service import QAService

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/qa/ask", response_model=AnswerResult)
async def ask_question(
    request: QARequest,
    qa_service: QAService = Depends(get_qa_service),
    history_store: QAHistoryStore = Depends(get_qa_history_store),
):
    """智能问答: 向量检索 + 图谱检索 → LLM 生成答案"""
    if not request.question.strip():
        raise HTTPException(status_code=400, detail="问题不能为空")
    try:
        result = await qa_service.answer(
            question=request.question,
            case_facts=request.case_facts,
            use_graph=request.use_graph,
            top_k=request.top_k,
            use_rewrite=request.use_rewrite,
            use_rerank=request.use_rerank,
        )
        try:
            await history_store.save_record(
                question=request.question,
                answer=result.answer,
                sources=[source.model_dump() for source in result.sources],
                entities=result.entities,
                rewritten_queries=result.rewritten_queries,
                model=result.model,
                trace_id=result.trace_id,
                use_graph=request.use_graph,
                top_k=request.top_k,
            )
        except Exception:
            logger.exception("问答历史保存失败")
        return result
    except Exception:
        logger.exception("问答处理失败")
        raise HTTPException(status_code=500, detail="问答处理失败，请稍后重试")


@router.get("/qa/history", response_model=QAHistoryListResponse)
async def list_qa_history(
    limit: int = 50,
    history_store: QAHistoryStore = Depends(get_qa_history_store),
):
    items = await history_store.list_records(limit=limit)
    return QAHistoryListResponse(items=[QAHistoryRecord(**item) for item in items], total=len(items))


@router.get("/qa/history/{record_id}", response_model=QAHistoryRecord)
async def get_qa_history(
    record_id: str,
    history_store: QAHistoryStore = Depends(get_qa_history_store),
):
    record = await history_store.get_record(record_id)
    if record is None:
        raise HTTPException(status_code=404, detail="问答记录不存在")
    return QAHistoryRecord(**record)


@router.get("/qa/history/{record_id}/export", response_class=PlainTextResponse)
async def export_qa_history(
    record_id: str,
    history_store: QAHistoryStore = Depends(get_qa_history_store),
):
    record = await history_store.get_record(record_id)
    if record is None:
        raise HTTPException(status_code=404, detail="问答记录不存在")
    return PlainTextResponse(
        content=history_store.build_markdown_report(record),
        media_type="text/markdown; charset=utf-8",
    )


@router.delete("/qa/history/{record_id}")
async def delete_qa_history(
    record_id: str,
    history_store: QAHistoryStore = Depends(get_qa_history_store),
):
    deleted = await history_store.delete_record(record_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="问答记录不存在")
    return {"success": True}
