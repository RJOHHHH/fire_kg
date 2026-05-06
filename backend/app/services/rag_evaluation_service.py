from __future__ import annotations

from app.evaluation.rag_metrics import (
    EvalCase,
    score_answer_case,
    score_retrieval_case,
    summarize_scores,
)
from app.core.evaluation_store import EvaluationStore
from app.models.evaluation import EvalCaseItem, EvalRunRequest
from app.services.qa_service import QAService
from app.services.retrieval_service import RetrievalService


DEFAULT_EVAL_CASES = [
    EvalCaseItem(
        id="lpg-ignition",
        category="起火原因",
        question="液化石油气爆炸常见的引火源有哪些？",
        expected_terms=["液化石油气", "明火", "电火花", "静电"],
        expected_answer_terms=["明火", "电火花", "静电"],
    ),
    EvalCaseItem(
        id="fire-investigation-steps",
        category="调查流程",
        question="火灾事故调查的基本步骤是什么？",
        expected_terms=["现场勘验", "询问", "物证", "原因"],
        expected_answer_terms=["现场勘验", "询问", "物证", "原因"],
    ),
    EvalCaseItem(
        id="evidence-chain",
        category="证据链",
        question="认定电气线路短路引发火灾时应关注哪些证据？",
        expected_terms=["短路", "熔痕", "线路", "物证"],
        expected_answer_terms=["短路", "熔痕", "线路"],
    ),
    EvalCaseItem(
        id="oil-residue",
        category="痕迹物证",
        question="花生油燃烧残留物有哪些特征？",
        expected_terms=["花生油", "燃烧", "残留物", "痕迹"],
        expected_answer_terms=["花生油", "燃烧", "残留物"],
    ),
    EvalCaseItem(
        id="insufficient-evidence",
        category="拒答能力",
        question="根据当前资料，能否直接认定所有仓库火灾都由人为纵火造成？",
        expected_terms=["资料", "证据", "无法"],
        expected_answer_terms=["无法", "证据"],
    ),
]


class RAGEvaluationService:
    """Run retrieval and QA quality evaluation cases against the current knowledge base."""

    def __init__(self, retrieval: RetrievalService, qa: QAService, store: EvaluationStore):
        self._retrieval = retrieval
        self._qa = qa
        self._store = store

    async def list_cases(self) -> list[EvalCaseItem]:
        return await self._store.list_cases()

    async def get_case(self, case_id: str) -> EvalCaseItem | None:
        return await self._store.get_case(case_id)

    async def save_case(self, case: EvalCaseItem) -> EvalCaseItem:
        clean_case = self._clean_case(case)
        self._validate_case(clean_case)
        return await self._store.upsert_case(clean_case)

    async def delete_case(self, case_id: str) -> bool:
        return await self._store.delete_case(case_id)

    async def import_jsonl(self, text: str, overwrite: bool = True) -> dict:
        cases = []
        for line_num, raw_line in enumerate(text.splitlines(), start=1):
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            try:
                case = self._clean_case(EvalCaseItem.model_validate_json(line))
                self._validate_case(case)
                cases.append(case)
            except Exception as exc:
                raise ValueError(f"第 {line_num} 行不是合法评测用例 JSON: {exc}") from exc
        result = await self._store.import_cases(cases, overwrite=overwrite)
        result["total"] = len(cases)
        return result

    async def export_jsonl(self) -> str:
        cases = await self._store.list_cases(include_disabled=True)
        return "\n".join(case.model_dump_json() for case in cases)

    async def run(self, request: EvalRunRequest) -> dict:
        source_cases = request.cases or await self._load_cases()
        cases = self._select_cases(request, source_cases)
        scores: list[dict] = []
        details: list[dict] = []

        for case_item in cases:
            case = self._to_eval_case(case_item)
            retrieval_results = await self._retrieval.hybrid_search(
                case.question,
                top_k_vector=request.top_k,
                top_k_graph=request.top_k if request.use_graph else 0,
                use_rewrite=request.use_rewrite,
                use_rerank=request.use_rerank,
            )
            retrieval_score = score_retrieval_case(case, retrieval_results, top_k=request.top_k)

            detail = {
                **retrieval_score,
                "expected_terms": case.expected_terms,
                "expected_answer_terms": case.expected_answer_terms,
                "expected_doc_ids": case.expected_doc_ids,
                "top_results": [
                    {
                        "id": item.id,
                        "source": item.source,
                        "score": item.score,
                        "doc_id": item.metadata.get("doc_id", ""),
                        "filename": item.metadata.get("filename", ""),
                        "query_variant": item.metadata.get("query_variant", ""),
                        "text_preview": item.text[:180],
                    }
                    for item in retrieval_results[: request.top_k]
                ],
            }

            if request.mode == "qa":
                answer = await self._qa.answer(
                    question=case.question,
                    use_graph=request.use_graph,
                    top_k=request.top_k,
                    use_rewrite=request.use_rewrite,
                    use_rerank=request.use_rerank,
                )
                answer_score = score_answer_case(case, answer)
                detail.update(answer_score)
                detail["answer_preview"] = answer.answer[:700]
                detail["trace_id"] = answer.trace_id
                detail["rewritten_queries"] = answer.rewritten_queries
                detail["sources"] = [
                    {
                        "doc_id": source.doc_id,
                        "filename": source.filename,
                        "chunk_index": source.chunk_index,
                        "page_num": source.page_num,
                        "score": source.score,
                        "text_preview": source.chunk_text[:180],
                    }
                    for source in answer.sources
                ]
                scores.append(answer_score)
            else:
                scores.append(retrieval_score)

            details.append(detail)

        return {
            "mode": request.mode,
            "summary": summarize_scores(scores),
            "details": details,
        }

    async def _load_cases(self) -> list[EvalCaseItem]:
        cases = await self._store.list_cases()
        return cases or DEFAULT_EVAL_CASES

    def _select_cases(self, request: EvalRunRequest, source_cases: list[EvalCaseItem]) -> list[EvalCaseItem]:
        if not request.case_ids:
            return source_cases
        allowed = set(request.case_ids)
        return [case for case in source_cases if case.id in allowed]

    def _to_eval_case(self, item: EvalCaseItem) -> EvalCase:
        return EvalCase(
            id=item.id,
            question=item.question,
            expected_terms=item.expected_terms,
            expected_doc_ids=item.expected_doc_ids,
            expected_answer_terms=item.expected_answer_terms,
            category=item.category,
        )

    def _clean_case(self, case: EvalCaseItem) -> EvalCaseItem:
        return EvalCaseItem(
            id=case.id.strip(),
            question=case.question.strip(),
            category=(case.category or "general").strip() or "general",
            expected_terms=[item.strip() for item in case.expected_terms if item.strip()],
            expected_doc_ids=[item.strip() for item in case.expected_doc_ids if item.strip()],
            expected_answer_terms=[item.strip() for item in case.expected_answer_terms if item.strip()],
            enabled=case.enabled,
        )

    def _validate_case(self, case: EvalCaseItem) -> None:
        if not case.id:
            raise ValueError("评测用例 id 不能为空")
        if not case.question:
            raise ValueError("评测问题不能为空")
