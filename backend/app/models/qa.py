from pydantic import BaseModel, Field
from app.models.agent import GoalPlan


class QARequest(BaseModel):
    question: str
    case_facts: str = ""
    use_graph: bool = True
    top_k: int = 5
    use_rewrite: bool = True
    use_rerank: bool = True


class Source(BaseModel):
    citation_id: int = 0
    doc_id: str
    filename: str
    chunk_text: str
    chunk_index: int = 0
    page_num: int | None = None
    score: float = 0.0
    source_type: str = "vector"
    query_variant: str = ""


class AnswerResult(BaseModel):
    answer: str
    sources: list[Source] = Field(default_factory=list)
    entities: list[str] = Field(default_factory=list)
    model: str = ""
    trace_id: str = ""
    rewritten_queries: list[str] = Field(default_factory=list)
    plan: GoalPlan | None = None


class QAHistoryRecord(BaseModel):
    id: str
    question: str
    answer: str
    sources: list[Source] = Field(default_factory=list)
    entities: list[str] = Field(default_factory=list)
    rewritten_queries: list[str] = Field(default_factory=list)
    model: str = ""
    trace_id: str = ""
    use_graph: bool = True
    top_k: int = 5
    created_at: str = ""


class QAHistoryListResponse(BaseModel):
    items: list[QAHistoryRecord]
    total: int


class SearchRequest(BaseModel):
    query: str
    mode: str = "hybrid"  # hybrid | vector | graph
    top_k: int = 10
    use_rewrite: bool = True
    use_rerank: bool = True


class SearchResultItem(BaseModel):
    id: str
    text: str
    score: float = 0.0
    source: str = ""  # vector | graph
    metadata: dict = Field(default_factory=dict)


class SearchResponse(BaseModel):
    results: list[SearchResultItem]
    total: int
    trace_id: str = ""
    rewritten_queries: list[str] = Field(default_factory=list)
