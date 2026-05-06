import logging

from fastapi import APIRouter, Depends, HTTPException, Response

from app.api.dependencies import get_rag_evaluation_service
from app.models.evaluation import EvalCaseImportRequest, EvalCaseItem, EvalRunRequest, EvalRunResponse
from app.services.rag_evaluation_service import RAGEvaluationService

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/evaluation/cases")
async def list_eval_cases(
    evaluation_service: RAGEvaluationService = Depends(get_rag_evaluation_service),
):
    """返回评测问题集。"""
    cases = await evaluation_service.list_cases()
    return {"items": [case.model_dump() for case in cases], "total": len(cases)}


@router.post("/evaluation/cases")
async def save_eval_case(
    request: EvalCaseItem,
    evaluation_service: RAGEvaluationService = Depends(get_rag_evaluation_service),
):
    """新增或更新评测用例。"""
    try:
        case = await evaluation_service.save_case(request)
        return {"success": True, "item": case.model_dump()}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.delete("/evaluation/cases/{case_id}")
async def delete_eval_case(
    case_id: str,
    evaluation_service: RAGEvaluationService = Depends(get_rag_evaluation_service),
):
    """删除评测用例。"""
    ok = await evaluation_service.delete_case(case_id)
    if not ok:
        raise HTTPException(status_code=404, detail="评测用例不存在")
    return {"success": True, "case_id": case_id}


@router.post("/evaluation/cases/import")
async def import_eval_cases(
    request: EvalCaseImportRequest,
    evaluation_service: RAGEvaluationService = Depends(get_rag_evaluation_service),
):
    """按 JSONL 文本批量导入评测用例。"""
    try:
        return await evaluation_service.import_jsonl(request.text, overwrite=request.overwrite)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/evaluation/cases/export")
async def export_eval_cases(
    evaluation_service: RAGEvaluationService = Depends(get_rag_evaluation_service),
):
    """导出评测用例 JSONL 文本。"""
    text = await evaluation_service.export_jsonl()
    return Response(
        content=text,
        media_type="application/x-ndjson; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="rag_eval_cases.jsonl"'},
    )


@router.post("/evaluation/run", response_model=EvalRunResponse)
async def run_evaluation(
    request: EvalRunRequest,
    evaluation_service: RAGEvaluationService = Depends(get_rag_evaluation_service),
):
    """运行检索或问答质量评测。"""
    try:
        return await evaluation_service.run(request)
    except Exception:
        logger.exception("RAG 质量评测失败")
        raise HTTPException(status_code=500, detail="质量评测失败，请稍后重试")
