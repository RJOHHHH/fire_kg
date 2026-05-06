import logging

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from app.api.dependencies import get_graph_service
from app.models.entity import SubGraphData, GraphStats
from app.services.graph_service import GraphService

logger = logging.getLogger(__name__)

router = APIRouter()


class ReviewUpdateRequest(BaseModel):
    status: str
    note: str = ""


class EntityEditRequest(BaseModel):
    name: str
    type: str
    description: str = ""
    evidence_text: str = ""
    source_chunk_id: str = ""
    page_num: int | None = None
    confidence: float = 0.75


class RelationEditRequest(BaseModel):
    from_entity: str
    to_entity: str
    relation: str
    description: str = ""
    evidence_text: str = ""
    source_chunk_id: str = ""
    page_num: int | None = None
    confidence: float = 0.7


class EntityMergeRequest(BaseModel):
    source_id: str
    target_id: str
    name: str = ""
    type: str = ""
    description: str = ""
    evidence_text: str = ""


@router.get("/kg/subgraph", response_model=SubGraphData)
async def get_subgraph(
    query: str = Query(..., description="实体名称"),
    hops: int = Query(2, ge=1, le=5),
    graph_service: GraphService = Depends(get_graph_service),
):
    """获取以某个实体为中心的子图"""
    try:
        return await graph_service.search_subgraph(query, hops=hops)
    except Exception:
        logger.exception("图谱子图查询失败")
        raise HTTPException(status_code=500, detail="图谱查询失败，请稍后重试")


@router.get("/kg/entities")
async def search_entities(
    keyword: str = Query(..., description="搜索关键词"),
    entity_type: str | None = Query(None, alias="type", description="实体类型过滤"),
    graph_service: GraphService = Depends(get_graph_service),
):
    """搜索实体"""
    entity_types = [t.strip() for t in entity_type.split(",")] if entity_type else None
    try:
        results = await graph_service.search_entities(keyword, entity_types)
        return {"entities": results, "total": len(results)}
    except Exception:
        logger.exception("实体搜索失败")
        raise HTTPException(status_code=500, detail="实体搜索失败，请稍后重试")


@router.get("/kg/stats", response_model=GraphStats)
async def get_graph_stats(
    graph_service: GraphService = Depends(get_graph_service),
):
    """图谱统计信息"""
    try:
        stats = await graph_service.stats()
        return GraphStats(**stats)
    except Exception:
        logger.exception("图谱统计失败")
        raise HTTPException(status_code=500, detail="图谱统计失败，请稍后重试")


@router.get("/kg/quality")
async def get_graph_quality(
    graph_service: GraphService = Depends(get_graph_service),
):
    """图谱质量概览: 质量等级、待审核数量、问题类型分布。"""
    try:
        return await graph_service.quality_overview()
    except Exception:
        logger.exception("图谱质量统计失败")
        raise HTTPException(status_code=500, detail="图谱质量统计失败，请稍后重试")


@router.get("/kg/review")
async def list_review_items(
    item_type: str = Query("entity", pattern="^(entity|relation)$"),
    status: str | None = Query(None, pattern="^(pending|approved|rejected)$"),
    quality_level: str | None = Query(None, pattern="^(high|medium|low|unrated)$"),
    limit: int = Query(100, ge=1, le=500),
    graph_service: GraphService = Depends(get_graph_service),
):
    """列出待人工审核的图谱节点或关系"""
    try:
        items = await graph_service.list_review_items(
            item_type=item_type,
            status=status,
            quality_level=quality_level,
            limit=limit,
        )
        return {"items": items, "total": len(items)}
    except Exception:
        logger.exception("图谱审核列表查询失败")
        raise HTTPException(status_code=500, detail="审核列表查询失败，请稍后重试")


@router.patch("/kg/review/{item_type}/{item_id}")
async def update_review_status(
    item_type: str,
    item_id: str,
    request: ReviewUpdateRequest,
    graph_service: GraphService = Depends(get_graph_service),
):
    """更新节点或关系的人工审核状态"""
    if item_type not in {"entity", "relation"}:
        raise HTTPException(status_code=400, detail="item_type 必须是 entity 或 relation")
    if request.status not in {"pending", "approved", "rejected"}:
        raise HTTPException(status_code=400, detail="status 必须是 pending / approved / rejected")
    try:
        ok = await graph_service.update_review_status(
            item_type=item_type,
            item_id=item_id,
            status=request.status,
            note=request.note,
        )
        if not ok:
            raise HTTPException(status_code=404, detail="审核对象不存在")
        return {"success": True, "item_type": item_type, "item_id": item_id, "status": request.status}
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception:
        logger.exception("图谱审核状态更新失败")
        raise HTTPException(status_code=500, detail="审核状态更新失败，请稍后重试")


@router.patch("/kg/review/entity/{item_id}/edit")
async def edit_entity(
    item_id: str,
    request: EntityEditRequest,
    graph_service: GraphService = Depends(get_graph_service),
):
    """编辑审核中的节点名称、类型、描述和证据。"""
    try:
        ok = await graph_service.update_entity(
            item_id=item_id,
            name=request.name,
            entity_type=request.type,
            description=request.description,
            evidence_text=request.evidence_text,
            source_chunk_id=request.source_chunk_id,
            page_num=request.page_num,
            confidence=request.confidence,
        )
        if not ok:
            raise HTTPException(status_code=404, detail="节点不存在")
        return {"success": True, "item_type": "entity", "item_id": item_id}
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception:
        logger.exception("节点编辑失败")
        raise HTTPException(status_code=500, detail="节点编辑失败，请稍后重试")


@router.patch("/kg/review/relation/{item_id}/edit")
async def edit_relation(
    item_id: str,
    request: RelationEditRequest,
    graph_service: GraphService = Depends(get_graph_service),
):
    """编辑审核中的关系起点、终点、关系类型、描述和证据。"""
    try:
        ok = await graph_service.update_relation(
            item_id=item_id,
            from_entity=request.from_entity,
            to_entity=request.to_entity,
            relation=request.relation,
            description=request.description,
            evidence_text=request.evidence_text,
            source_chunk_id=request.source_chunk_id,
            page_num=request.page_num,
            confidence=request.confidence,
        )
        if not ok:
            raise HTTPException(status_code=404, detail="关系或端点节点不存在")
        return {"success": True, "item_type": "relation", "item_id": item_id}
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception:
        logger.exception("关系编辑失败")
        raise HTTPException(status_code=500, detail="关系编辑失败，请稍后重试")


@router.post("/kg/review/entity/merge")
async def merge_entity(
    request: EntityMergeRequest,
    graph_service: GraphService = Depends(get_graph_service),
):
    """将重复节点软合并到目标节点。"""
    if not request.source_id.strip() or not request.target_id.strip():
        raise HTTPException(status_code=400, detail="source_id 和 target_id 不能为空")
    if request.source_id.strip() == request.target_id.strip():
        raise HTTPException(status_code=400, detail="不能合并到自身")
    try:
        ok = await graph_service.merge_entities(
            source_id=request.source_id,
            target_id=request.target_id,
            name=request.name,
            entity_type=request.type,
            description=request.description,
            evidence_text=request.evidence_text,
        )
        if not ok:
            raise HTTPException(status_code=404, detail="来源节点或目标节点不存在")
        return {"success": True, "source_id": request.source_id, "target_id": request.target_id}
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception:
        logger.exception("节点合并失败")
        raise HTTPException(status_code=500, detail="节点合并失败，请稍后重试")
