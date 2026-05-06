from pydantic import BaseModel, Field


class TranscriptCreateRequest(BaseModel):
    title: str
    person_name: str = ""
    role: str = ""
    transcript_time: str = ""
    case_id: str = ""
    text: str


class TranscriptRecord(BaseModel):
    id: str
    title: str
    person_name: str = ""
    role: str = ""
    transcript_time: str = ""
    case_id: str = ""
    text: str = ""
    statement_count: int = 0
    created_at: str = ""


class TranscriptListResponse(BaseModel):
    items: list[TranscriptRecord]
    total: int


class StatementRecord(BaseModel):
    id: str
    transcript_id: str
    sequence: int = 0
    speaker: str = ""
    statement_type: str = "fact"
    time_text: str = ""
    normalized_time: int | None = None
    location: str = ""
    subject: str = ""
    action: str = ""
    object: str = ""
    polarity: str = "affirmed"
    certainty: str = "high"
    evidence_text: str = ""


class StatementListResponse(BaseModel):
    items: list[StatementRecord]
    total: int


class TranscriptCompareRequest(BaseModel):
    transcript_ids: list[str] = Field(default_factory=list)


class ConflictItem(BaseModel):
    id: str
    conflict_type: str
    severity: str
    statement_a: StatementRecord
    statement_b: StatementRecord
    explanation: str
    follow_up_questions: list[str] = Field(default_factory=list)


class TimelineItem(BaseModel):
    transcript_id: str
    speaker: str
    time_text: str
    normalized_time: int | None = None
    action: str = ""
    object: str = ""
    location: str = ""
    evidence_text: str = ""


class BehaviorMatrixRow(BaseModel):
    speaker: str
    transcript_id: str
    actions: dict[str, int] = Field(default_factory=dict)
    risky_objects: list[str] = Field(default_factory=list)


class TranscriptCompareResponse(BaseModel):
    transcript_ids: list[str]
    statement_count: int
    conflict_count: int
    conflicts: list[ConflictItem]
    timeline: list[TimelineItem]
    matrix: list[BehaviorMatrixRow]
    report_markdown: str = ""
