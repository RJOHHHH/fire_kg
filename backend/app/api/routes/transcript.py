import logging

from fastapi import APIRouter, Depends, HTTPException

from app.api.dependencies import get_transcript_service
from app.models.document import APIResponse
from app.models.transcript import (
    StatementListResponse,
    TranscriptCompareRequest,
    TranscriptCompareResponse,
    TranscriptCreateRequest,
    TranscriptListResponse,
    TranscriptRecord,
)
from app.services.transcript_service import TranscriptService

logger = logging.getLogger(__name__)
router = APIRouter()


@router.post("/transcripts", response_model=TranscriptRecord)
async def create_transcript(
    request: TranscriptCreateRequest,
    service: TranscriptService = Depends(get_transcript_service),
):
    try:
        return await service.create_transcript(
            title=request.title,
            person_name=request.person_name,
            role=request.role,
            transcript_time=request.transcript_time,
            case_id=request.case_id,
            text=request.text,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception:
        logger.exception("创建笔录失败")
        raise HTTPException(status_code=500, detail="创建笔录失败，请稍后重试")


@router.get("/transcripts", response_model=TranscriptListResponse)
async def list_transcripts(
    limit: int = 100,
    service: TranscriptService = Depends(get_transcript_service),
):
    items = await service.list_transcripts(limit=limit)
    return TranscriptListResponse(items=[TranscriptRecord(**item) for item in items], total=len(items))


@router.get("/transcripts/{transcript_id}/statements", response_model=StatementListResponse)
async def list_statements(
    transcript_id: str,
    service: TranscriptService = Depends(get_transcript_service),
):
    transcript = await service.get_transcript(transcript_id)
    if transcript is None:
        raise HTTPException(status_code=404, detail="笔录不存在")
    items = await service.get_statements(transcript_id)
    return StatementListResponse(items=items, total=len(items))


@router.post("/transcripts/compare", response_model=TranscriptCompareResponse)
async def compare_transcripts(
    request: TranscriptCompareRequest,
    service: TranscriptService = Depends(get_transcript_service),
):
    try:
        return await service.compare(request.transcript_ids)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception:
        logger.exception("笔录对比失败")
        raise HTTPException(status_code=500, detail="笔录对比失败，请稍后重试")


@router.delete("/transcripts/{transcript_id}")
async def delete_transcript(
    transcript_id: str,
    service: TranscriptService = Depends(get_transcript_service),
):
    deleted = await service.delete_transcript(transcript_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="笔录不存在")
    return APIResponse(success=True, data={"deleted": True})
