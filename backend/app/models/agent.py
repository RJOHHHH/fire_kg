from pydantic import BaseModel, Field


class PlanStep(BaseModel):
    id: str = ""
    title: str = ""
    purpose: str = ""
    inputs: list[str] = Field(default_factory=list)
    outputs: list[str] = Field(default_factory=list)
    decision_gate: str = ""


class EvidenceCheck(BaseModel):
    category: str = ""
    items: list[str] = Field(default_factory=list)
    why: str = ""
    status: str = "required"


class GoalPlan(BaseModel):
    route: str = "general_qa"
    task_type: str = "知识问答"
    objective: str = ""
    summary: str = ""
    priority_sources: list[str] = Field(default_factory=list)
    search_queries: list[str] = Field(default_factory=list)
    steps: list[PlanStep] = Field(default_factory=list)
    evidence_checks: list[EvidenceCheck] = Field(default_factory=list)
    clarifying_questions: list[str] = Field(default_factory=list)
    stop_conditions: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    confidence: float = 0.0


class PlannerRequest(BaseModel):
    question: str
    case_facts: str = ""


class PlannerResponse(GoalPlan):
    trace_id: str = ""
