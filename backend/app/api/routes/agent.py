import logging

from fastapi import APIRouter, Depends, HTTPException

from app.api.dependencies import get_goal_planner_service
from app.config import settings
from app.core.rag_trace import RAGTrace
from app.models.agent import PlannerRequest, PlannerResponse
from app.services.planner_service import GoalPlannerService

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/agent/plan", response_model=PlannerResponse)
async def build_plan(
    request: PlannerRequest,
    planner: GoalPlannerService = Depends(get_goal_planner_service),
):
    if not request.question.strip():
        raise HTTPException(status_code=400, detail="问题不能为空")

    trace = RAGTrace(
        "goal_plan",
        enabled=settings.rag_trace_enabled,
        attributes={
            "question": request.question,
            "case_facts_length": len(request.case_facts.strip()),
        },
    )
    try:
        with trace.span("planning"):
            plan = planner.plan(request.question, case_facts=request.case_facts)
        trace.finish(route=plan.route, step_count=len(plan.steps))
        return PlannerResponse(**plan.model_dump(), trace_id=trace.trace_id)
    except Exception:
        logger.exception("目标规划失败")
        raise HTTPException(status_code=500, detail="目标规划失败，请稍后重试")
