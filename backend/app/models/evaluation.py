from typing import Literal

from pydantic import BaseModel, Field


class EvalCaseItem(BaseModel):
    id: str
    question: str
    expected_terms: list[str] = Field(default_factory=list)
    expected_doc_ids: list[str] = Field(default_factory=list)
    expected_answer_terms: list[str] = Field(default_factory=list)
    category: str = "general"
    enabled: bool = True


class EvalCaseImportRequest(BaseModel):
    text: str
    overwrite: bool = True


class EvalRunRequest(BaseModel):
    mode: Literal["retrieval", "qa"] = "retrieval"
    case_ids: list[str] = Field(default_factory=list)
    cases: list[EvalCaseItem] = Field(default_factory=list)
    top_k: int = Field(5, ge=1, le=20)
    use_graph: bool = True
    use_rewrite: bool = True
    use_rerank: bool = True


class EvalRunResponse(BaseModel):
    mode: str
    summary: dict = Field(default_factory=dict)
    details: list[dict] = Field(default_factory=list)
