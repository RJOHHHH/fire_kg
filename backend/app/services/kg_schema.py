"""Knowledge-graph schema helpers for fire/explosion investigation extraction."""

from __future__ import annotations

from typing import Any


ENTITY_TYPES = [
    "ACCIDENT",          # 火灾/爆炸事故案件
    "SITE",              # 事发场所
    "FIRE_ORIGIN",       # 起火源/起火点
    "IGNITION_SOURCE",   # 引火源
    "EXPLOSIVE",         # 爆炸物/爆炸性物质
    "COMBUSTIBLE",       # 燃烧物/可燃物
    "PHYSICAL_EVIDENCE", # 痕迹物证
    "PERSON_ACTION",     # 人员行为
    "VIOLATION",         # 违法行为
    "CHARGE",            # 罪名
    "DISPOSAL",          # 处置措施
    "REGULATION",        # 法律法规
    "TECH_STANDARD",     # 技术标准
    "HAZARDOUS_CHEM",    # 危险化学品
]

ENTITY_TYPE_SET = set(ENTITY_TYPES)

RELATION_TYPES = [
    "IGNITES",
    "PRODUCES",
    "VIOLATES",
    "INVOLVES",
    "LOCATED_AT",
    "CAUSES",
    "CONSTITUTES",
    "CITES",
    "CONTAINS",
    "DISPOSES",
    "RELATED_TO",
]

RELATION_TYPE_SET = set(RELATION_TYPES)

ANY_ENTITY = ENTITY_TYPE_SET | {"UNKNOWN"}

RELATION_SCHEMA: dict[str, tuple[set[str], set[str]]] = {
    "IGNITES": (
        {"IGNITION_SOURCE", "FIRE_ORIGIN", "PERSON_ACTION"},
        {"COMBUSTIBLE", "EXPLOSIVE", "HAZARDOUS_CHEM", "ACCIDENT"},
    ),
    "PRODUCES": (
        {"ACCIDENT", "EXPLOSIVE", "COMBUSTIBLE", "IGNITION_SOURCE", "PERSON_ACTION"},
        {"PHYSICAL_EVIDENCE", "ACCIDENT"},
    ),
    "VIOLATES": (
        {"PERSON_ACTION", "VIOLATION"},
        {"REGULATION", "TECH_STANDARD", "VIOLATION"},
    ),
    "INVOLVES": (
        {"ACCIDENT", "SITE", "PERSON_ACTION"},
        ANY_ENTITY,
    ),
    "LOCATED_AT": (
        {"ACCIDENT", "FIRE_ORIGIN", "IGNITION_SOURCE", "EXPLOSIVE", "COMBUSTIBLE", "PHYSICAL_EVIDENCE", "HAZARDOUS_CHEM"},
        {"SITE"},
    ),
    "CAUSES": (
        {"IGNITION_SOURCE", "FIRE_ORIGIN", "EXPLOSIVE", "COMBUSTIBLE", "HAZARDOUS_CHEM", "PERSON_ACTION"},
        {"ACCIDENT", "PHYSICAL_EVIDENCE", "DISPOSAL"},
    ),
    "CONSTITUTES": (
        {"PERSON_ACTION", "VIOLATION"},
        {"CHARGE"},
    ),
    "CITES": (
        {"TECH_STANDARD", "REGULATION"},
        {"REGULATION", "TECH_STANDARD"},
    ),
    "CONTAINS": (
        {"SITE", "ACCIDENT"},
        {"EXPLOSIVE", "COMBUSTIBLE", "HAZARDOUS_CHEM", "FIRE_ORIGIN", "IGNITION_SOURCE", "PHYSICAL_EVIDENCE"},
    ),
    "DISPOSES": (
        {"DISPOSAL"},
        {"ACCIDENT", "EXPLOSIVE", "COMBUSTIBLE", "HAZARDOUS_CHEM"},
    ),
    "RELATED_TO": (
        ANY_ENTITY,
        ANY_ENTITY,
    ),
}


def normalize_entity_type(entity_type: str | None) -> str:
    value = (entity_type or "UNKNOWN").strip().upper()
    return value if value in ENTITY_TYPE_SET else "UNKNOWN"


def normalize_relation_type(relation_type: str | None) -> str:
    value = (relation_type or "RELATED_TO").strip().upper()
    return value if value in RELATION_TYPE_SET else "RELATED_TO"


def normalize_confidence(value: Any, default: float = 0.0) -> float:
    try:
        score = float(value)
    except (TypeError, ValueError):
        return default
    if score < 0:
        return 0.0
    if score > 1:
        return 1.0
    return score


def is_relation_allowed(relation_type: str, from_type: str, to_type: str) -> bool:
    relation = normalize_relation_type(relation_type)
    source_types, target_types = RELATION_SCHEMA.get(relation, RELATION_SCHEMA["RELATED_TO"])
    return normalize_entity_type(from_type) in source_types and normalize_entity_type(to_type) in target_types


def relation_validation_status(relation_type: str, from_type: str, to_type: str) -> str:
    """Return valid, reverse_valid, or invalid for a candidate relation."""
    if is_relation_allowed(relation_type, from_type, to_type):
        return "valid"
    if is_relation_allowed(relation_type, to_type, from_type):
        return "reverse_valid"
    return "invalid"
