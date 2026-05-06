from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any


@dataclass
class EvalCase:
    id: str
    question: str
    expected_terms: list[str] = field(default_factory=list)
    expected_doc_ids: list[str] = field(default_factory=list)
    expected_answer_terms: list[str] = field(default_factory=list)
    category: str = "general"


def score_retrieval_case(case: EvalCase, results: list[Any], top_k: int) -> dict:
    top_results = results[:top_k]
    joined_text = "\n".join(getattr(item, "text", "") for item in top_results)
    doc_ids = {
        (getattr(item, "metadata", {}) or {}).get("doc_id", "")
        for item in top_results
    }

    term_hits = [term for term in case.expected_terms if term and term in joined_text]
    doc_hits = [doc_id for doc_id in case.expected_doc_ids if doc_id and doc_id in doc_ids]
    term_recall = len(term_hits) / len(case.expected_terms) if case.expected_terms else 1.0
    doc_recall = len(doc_hits) / len(case.expected_doc_ids) if case.expected_doc_ids else 1.0

    return {
        "case_id": case.id,
        "question": case.question,
        "category": case.category,
        "top_k": top_k,
        "term_recall": round(term_recall, 4),
        "doc_recall": round(doc_recall, 4),
        "term_hits": term_hits,
        "doc_hits": doc_hits,
        "result_count": len(top_results),
        "passed": term_recall >= 0.5 and doc_recall >= 0.5,
    }


def score_answer_case(case: EvalCase, answer: Any) -> dict:
    answer_text = getattr(answer, "answer", "") or ""
    sources = getattr(answer, "sources", []) or []
    source_text = "\n".join(getattr(item, "chunk_text", "") or "" for item in sources)
    source_doc_ids = {getattr(item, "doc_id", "") for item in sources}

    answer_terms = case.expected_answer_terms or case.expected_terms
    answer_hits = [term for term in answer_terms if term and term in answer_text]
    source_hits = [term for term in case.expected_terms if term and term in source_text]
    doc_hits = [doc_id for doc_id in case.expected_doc_ids if doc_id and doc_id in source_doc_ids]

    answer_term_recall = len(answer_hits) / len(answer_terms) if answer_terms else 1.0
    source_term_recall = len(source_hits) / len(case.expected_terms) if case.expected_terms else 1.0
    doc_recall = len(doc_hits) / len(case.expected_doc_ids) if case.expected_doc_ids else 1.0
    citation_coverage = _citation_coverage(answer_text, len(sources))
    no_evidence_refusal = _is_no_evidence_refusal(answer_text)

    has_expected_content = bool(answer_terms or case.expected_terms or case.expected_doc_ids)
    passed = (
        answer_term_recall >= 0.5
        and source_term_recall >= 0.5
        and doc_recall >= 0.5
        and (citation_coverage >= 0.5 or no_evidence_refusal is True)
        and (bool(sources) or not has_expected_content or no_evidence_refusal is True)
    )

    return {
        "case_id": case.id,
        "question": case.question,
        "category": case.category,
        "answer_term_recall": round(answer_term_recall, 4),
        "source_term_recall": round(source_term_recall, 4),
        "doc_recall": round(doc_recall, 4),
        "citation_coverage": round(citation_coverage, 4),
        "answer_term_hits": answer_hits,
        "source_term_hits": source_hits,
        "doc_hits": doc_hits,
        "source_count": len(sources),
        "no_evidence_refusal": no_evidence_refusal,
        "passed": passed,
    }


def summarize_scores(scores: list[dict]) -> dict:
    if not scores:
        return {
            "case_count": 0,
            "pass_rate": 0.0,
            "avg_term_recall": 0.0,
            "avg_doc_recall": 0.0,
            "avg_answer_term_recall": 0.0,
            "avg_source_term_recall": 0.0,
            "avg_citation_coverage": 0.0,
        }

    summary = {
        "case_count": len(scores),
        "pass_rate": round(sum(1 for item in scores if item["passed"]) / len(scores), 4),
    }
    for key in [
        "term_recall",
        "doc_recall",
        "answer_term_recall",
        "source_term_recall",
        "citation_coverage",
    ]:
        values = [item[key] for item in scores if key in item]
        if values:
            summary[f"avg_{key}"] = round(sum(values) / len(values), 4)
    return summary


def _citation_coverage(answer_text: str, source_count: int) -> float:
    if source_count <= 0:
        return 0.0
    used = {
        int(match)
        for match in re.findall(r"\[(\d+)\]", answer_text)
        if 1 <= int(match) <= source_count
    }
    if used:
        return min(1.0, len(used) / source_count)
    return 1.0 if "参考来源" in answer_text else 0.0


def _is_no_evidence_refusal(answer_text: str) -> bool:
    text = answer_text.strip()
    if not text:
        return False
    signals = ["证据不足", "资料不足", "无法判断", "无法确认", "未检索到", "没有足够"]
    return any(signal in text for signal in signals)
