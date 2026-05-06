import logging

from fastapi import APIRouter, UploadFile, File, Form, Depends, HTTPException, Query
from pydantic import BaseModel

from app.api.dependencies import get_document_service, get_vector_store_service
from app.models.document import APIResponse
from app.services.document_service import DocumentService
from app.services.vector_store_service import VectorStoreService

logger = logging.getLogger(__name__)

router = APIRouter()


class ParseCorrectionRequest(BaseModel):
    text: str
    note: str = ""
    reprocess: bool = False


class ProcessDocumentRequest(BaseModel):
    ingest_profile: str = "standard"
    build_graph: bool | None = None


@router.post("/documents/upload")
async def upload_document(
    file: UploadFile = File(...),
    force: bool = Form(False),
    doc_service: DocumentService = Depends(get_document_service),
):
    """上传文件, 只保存+创建记录, 不触发入库"""
    if not file.filename:
        raise HTTPException(status_code=400, detail="文件名不能为空")
    try:
        doc = await doc_service.upload(file, force=force)
        return APIResponse(success=True, data=doc)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception:
        logger.exception("文档上传失败")
        raise HTTPException(status_code=500, detail="上传失败，请稍后重试")


@router.post("/documents/{doc_id}/process")
async def process_document(
    doc_id: str,
    request: ProcessDocumentRequest | None = None,
    doc_service: DocumentService = Depends(get_document_service),
):
    """触发后台异步入库流程"""
    try:
        profile = request.ingest_profile if request else "standard"
        result = await doc_service.process(
            doc_id,
            ingest_profile=profile,
            build_graph=request.build_graph if request else None,
        )
        return APIResponse(success=True, data=result)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception:
        logger.exception("文档处理任务创建失败")
        raise HTTPException(status_code=500, detail="处理失败，请稍后重试")


@router.get("/documents/{doc_id}/status")
async def get_document_status(
    doc_id: str,
    doc_service: DocumentService = Depends(get_document_service),
):
    """查询文档处理状态"""
    status = await doc_service.get_status(doc_id)
    if status is None:
        raise HTTPException(status_code=404, detail="文档不存在")
    return APIResponse(success=True, data=status)


@router.get("/documents/{doc_id}/parse-preview")
async def get_parse_preview(
    doc_id: str,
    force: bool = Query(False, description="是否重新解析原文件并刷新自动解析缓存"),
    doc_service: DocumentService = Depends(get_document_service),
):
    """预览解析文本和切分效果，供人工纠错。"""
    try:
        preview = await doc_service.get_parse_preview(doc_id, force=force)
        return APIResponse(success=True, data=preview)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception:
        logger.exception("文档解析预览失败")
        raise HTTPException(status_code=500, detail="解析预览失败，请稍后重试")


@router.post("/documents/{doc_id}/parse-correction")
async def save_parse_correction(
    doc_id: str,
    request: ParseCorrectionRequest,
    doc_service: DocumentService = Depends(get_document_service),
):
    """保存人工修正后的解析文本，后续入库优先使用修正文。"""
    try:
        result = await doc_service.save_parse_correction(
            doc_id=doc_id,
            text=request.text,
            note=request.note,
            reprocess=request.reprocess,
        )
        return APIResponse(success=True, data=result)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception:
        logger.exception("保存解析修正失败")
        raise HTTPException(status_code=500, detail="保存解析修正失败，请稍后重试")


@router.post("/documents/{doc_id}/reprocess")
async def reprocess_document(
    doc_id: str,
    request: ProcessDocumentRequest | None = None,
    doc_service: DocumentService = Depends(get_document_service),
):
    """清理旧索引后重新处理"""
    try:
        profile = request.ingest_profile if request else None
        result = await doc_service.reprocess(
            doc_id,
            ingest_profile=profile,
            build_graph=request.build_graph if request else None,
        )
        return APIResponse(success=True, data=result)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception:
        logger.exception("文档重处理任务创建失败")
        raise HTTPException(status_code=500, detail="重处理失败，请稍后重试")


@router.get("/documents")
async def list_documents(
    page: int = 1,
    size: int = 20,
    doc_service: DocumentService = Depends(get_document_service),
):
    """文档列表 (分页)"""
    try:
        result = await doc_service.list_documents(page=page, size=size)
        return APIResponse(success=True, data=result)
    except Exception:
        logger.exception("查询文档列表失败")
        raise HTTPException(status_code=500, detail="查询失败，请稍后重试")


@router.get("/documents/{doc_id}/chunks")
async def get_document_chunks(
    doc_id: str,
    vec_svc: VectorStoreService = Depends(get_vector_store_service),
):
    """查看文档的切分结果"""
    try:
        chunks = await vec_svc.get_chunks_by_doc_id(doc_id)
        return APIResponse(success=True, data={"doc_id": doc_id, "chunks": chunks, "total": len(chunks)})
    except Exception:
        logger.exception("获取文档切分结果失败")
        raise HTTPException(status_code=500, detail="获取切分结果失败，请稍后重试")


@router.delete("/documents/{doc_id}")
async def delete_document(
    doc_id: str,
    doc_service: DocumentService = Depends(get_document_service),
):
    """安全删除: 移除文档引用, 仅删除无其他文档引用的孤儿实体/关系"""
    try:
        stats = await doc_service.delete_document(doc_id)
        return APIResponse(success=True, data=stats)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception:
        logger.exception("删除文档失败")
        raise HTTPException(status_code=500, detail="删除失败，请稍后重试")
