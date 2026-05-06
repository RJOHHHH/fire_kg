from pydantic import BaseModel, Field


class Entity(BaseModel):
    id: str = ""
    name: str
    type: str  # PERSON, ORG, LAW, SUBSTANCE, EQUIPMENT, TIME, LOCATION, CASE_NUM
    description: str = ""
    properties: dict = Field(default_factory=dict)
    source_text: str = ""
    source_doc_id: str = ""
    source_chunk_id: str = ""
    page_num: int | None = None
    evidence_text: str = ""
    confidence: float = 0.0


class Relation(BaseModel):
    from_entity: str  # entity name or id
    to_entity: str    # entity name or id
    relation: str     # VIOLATES, CAUSES, CITES, CONTAINS, INVOLVES, PRECEDES, RELATED_TO, SUPERVISES
    description: str = ""
    properties: dict = Field(default_factory=dict)
    source_doc_id: str = ""
    source_chunk_id: str = ""
    page_num: int | None = None
    evidence_text: str = ""
    confidence: float = 0.0
    validation_status: str = "valid"


class SubGraphData(BaseModel):
    nodes: list[dict] = Field(default_factory=list)
    edges: list[dict] = Field(default_factory=list)


class EntitySearchResult(BaseModel):
    id: str
    label: str
    properties: dict = Field(default_factory=dict)


class GraphStats(BaseModel):
    node_count: int
    relationship_count: int
    labels: list[dict] = Field(default_factory=list)
    quality_levels: list[dict] = Field(default_factory=list)
    review_statuses: list[dict] = Field(default_factory=list)
