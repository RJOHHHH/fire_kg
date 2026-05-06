"""Run a lightweight RAG retrieval/QA evaluation.

Usage from backend directory:

    python evals/rag_eval.py --dataset evals/rag_eval_dataset.example.jsonl
"""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.api.dependencies import get_document_store, get_qa_service, get_retrieval_service
from app.evaluation.rag_metrics import EvalCase, score_retrieval_case, summarize_scores


def load_cases(path: Path) -> list[EvalCase]:
    cases = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            data = json.loads(line)
            cases.append(EvalCase(
                id=data["id"],
                question=data["question"],
                expected_terms=data.get("expected_terms", []),
                expected_doc_ids=data.get("expected_doc_ids", []),
                expected_answer_terms=data.get("expected_answer_terms", []),
                category=data.get("category", "general"),
            ))
    return cases


async def run_eval(args) -> dict:
    await get_document_store().init()
    retrieval = get_retrieval_service()
    qa = get_qa_service()
    cases = load_cases(Path(args.dataset))

    scores = []
    details = []
    for case in cases:
        results = await retrieval.hybrid_search(
            case.question,
            top_k_vector=args.top_k,
            top_k_graph=args.top_k if args.use_graph else 0,
            use_rewrite=args.use_rewrite,
            use_rerank=args.use_rerank,
        )
        score = score_retrieval_case(case, results, top_k=args.top_k)
        scores.append(score)

        item = {
            **score,
            "top_results": [
                {
                    "id": r.id,
                    "source": r.source,
                    "score": r.score,
                    "doc_id": r.metadata.get("doc_id", ""),
                    "query_variant": r.metadata.get("query_variant", ""),
                    "text_preview": r.text[:160],
                }
                for r in results[:args.top_k]
            ],
        }
        if args.mode == "qa":
            answer = await qa.answer(
                question=case.question,
                use_graph=args.use_graph,
                top_k=args.top_k,
                use_rewrite=args.use_rewrite,
                use_rerank=args.use_rerank,
            )
            item["answer_preview"] = answer.answer[:500]
            item["trace_id"] = answer.trace_id
        details.append(item)

    return {"summary": summarize_scores(scores), "details": details}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", default="evals/rag_eval_dataset.example.jsonl")
    parser.add_argument("--output", default="")
    parser.add_argument("--mode", choices=["retrieval", "qa"], default="retrieval")
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--use-graph", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--use-rewrite", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--use-rerank", action=argparse.BooleanOptionalAction, default=True)
    args = parser.parse_args()

    result = asyncio.run(run_eval(args))
    text = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        Path(args.output).write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
