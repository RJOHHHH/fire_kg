"""Graph quality scoring for extracted fire/explosion knowledge graph items."""

from __future__ import annotations

from dataclasses import dataclass

from app.models.entity import Entity, Relation
from app.services.kg_schema import ENTITY_TYPE_SET, RELATION_TYPE_SET, normalize_confidence


HIGH_QUALITY_THRESHOLD = 0.8
MEDIUM_QUALITY_THRESHOLD = 0.6


@dataclass(frozen=True)
class QualityAssessment:
    score: float
    level: str
    review_priority: str
    issues: tuple[str, ...]

    def as_properties(self) -> dict:
        return {
            "quality_score": self.score,
            "quality_level": self.level,
            "review_priority": self.review_priority,
            "quality_issues": list(self.issues),
            "quality_issue_count": len(self.issues),
        }


def evaluate_entity_quality(entity: Entity) -> QualityAssessment:
    issues: list[str] = []
    confidence = normalize_confidence(entity.confidence, default=0.0)
    score = confidence if confidence > 0 else 0.5

    name = (entity.name or "").strip()
    entity_type = (entity.type or "").strip().upper()
    evidence = _clean_text(entity.evidence_text or entity.source_text)
    source_chunk_id = (entity.source_chunk_id or "").strip()

    if entity_type not in ENTITY_TYPE_SET:
        issues.append("unknown_entity_type")
        score -= 0.22
    if confidence < MEDIUM_QUALITY_THRESHOLD:
        issues.append("low_confidence")
    elif confidence < 0.75:
        issues.append("medium_confidence")
    if not evidence:
        issues.append("missing_evidence")
        score -= 0.18
    elif name and name not in evidence:
        issues.append("evidence_not_mentions_entity")
        score -= 0.08
    if not source_chunk_id:
        issues.append("missing_chunk_source")
        score -= 0.08
    if len(name) <= 1:
        issues.append("too_short_entity_name")
        score -= 0.12
    if not (entity.description or "").strip():
        issues.append("missing_description")
        score -= 0.04

    return _assessment(score, issues)


def evaluate_relation_quality(relation: Relation) -> QualityAssessment:
    issues: list[str] = []
    confidence = normalize_confidence(relation.confidence, default=0.0)
    score = confidence if confidence > 0 else 0.45

    from_name = (relation.from_entity or "").strip()
    to_name = (relation.to_entity or "").strip()
    relation_type = (relation.relation or "").strip().upper()
    evidence = _clean_text(relation.evidence_text or relation.description)
    source_chunk_id = (relation.source_chunk_id or "").strip()

    if relation_type not in RELATION_TYPE_SET:
        issues.append("unknown_relation_type")
        score -= 0.2
    if relation_type == "RELATED_TO":
        issues.append("generic_relation_type")
        score -= 0.08
    if from_name and to_name and from_name == to_name:
        issues.append("self_loop_relation")
        score -= 0.25
    if relation.validation_status == "auto_reversed":
        issues.append("auto_reversed_relation")
        score -= 0.05
    elif relation.validation_status not in {"valid", "auto_reversed"}:
        issues.append("invalid_schema_relation")
        score -= 0.28
    if confidence < MEDIUM_QUALITY_THRESHOLD:
        issues.append("low_confidence")
    elif confidence < 0.75:
        issues.append("medium_confidence")
    if not evidence:
        issues.append("missing_evidence")
        score -= 0.2
    else:
        missing_endpoint = bool((from_name and from_name not in evidence) or (to_name and to_name not in evidence))
        if missing_endpoint:
            issues.append("evidence_missing_relation_endpoint")
            score -= 0.1
    if not source_chunk_id:
        issues.append("missing_chunk_source")
        score -= 0.08

    return _assessment(score, issues)


def _assessment(score: float, issues: list[str]) -> QualityAssessment:
    clean_score = round(max(0.0, min(1.0, score)), 3)
    if clean_score >= HIGH_QUALITY_THRESHOLD and not _has_critical_issue(issues):
        level = "high"
    elif clean_score >= MEDIUM_QUALITY_THRESHOLD:
        level = "medium"
    else:
        level = "low"
    priority = {"high": "low", "medium": "medium", "low": "high"}[level]
    return QualityAssessment(
        score=clean_score,
        level=level,
        review_priority=priority,
        issues=tuple(dict.fromkeys(issues)),
    )


def _has_critical_issue(issues: list[str]) -> bool:
    critical = {
        "unknown_entity_type",
        "unknown_relation_type",
        "invalid_schema_relation",
        "self_loop_relation",
        "missing_evidence",
    }
    return any(issue in critical for issue in issues)


def _clean_text(value: str) -> str:
    return " ".join((value or "").split())
