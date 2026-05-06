import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

from app.services.planner_service import GoalPlannerService
from app.services.qa_service import QAService

if hasattr(asyncio, "WindowsSelectorEventLoopPolicy"):
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())


def test_answer_uses_fire_origin_plan_and_prompt():
    retrieval_mock = AsyncMock()
    llm_mock = AsyncMock()
    planner = GoalPlannerService()
    svc = QAService(retrieval=retrieval_mock, llm=llm_mock, planner=planner)

    retrieval_mock.hybrid_search.side_effect = [
        [
            SimpleNamespace(
                id="chunk-1",
                text="现场勘验显示配电箱附近有明显烧损。",
                score=0.93,
                source="vector",
                metadata={
                    "doc_id": "doc-1",
                    "filename": "A.pdf",
                    "chunk_index": 0,
                    "page_num": 2,
                },
            )
        ],
        [
            SimpleNamespace(
                id="chunk-1",
                text="现场勘验显示配电箱附近有明显烧损。",
                score=0.93,
                source="vector",
                metadata={
                    "doc_id": "doc-1",
                    "filename": "A.pdf",
                    "chunk_index": 0,
                    "page_num": 2,
                },
            )
        ],
        [
            SimpleNamespace(
                id="chunk-1",
                text="现场勘验显示配电箱附近有明显烧损。",
                score=0.93,
                source="vector",
                metadata={
                    "doc_id": "doc-1",
                    "filename": "A.pdf",
                    "chunk_index": 0,
                    "page_num": 2,
                },
            )
        ],
    ]
    llm_mock.generate_answer.return_value = (
        "### 结论\n- 起火区域在配电箱附近。[1]",
        "test-model",
    )

    result = asyncio.run(
        svc.answer(
            question="请判断这起火灾的起火点在哪里？",
            case_facts="现场东侧发现配电箱和明显烧损。",
            use_graph=True,
            top_k=3,
        )
    )

    assert result.plan is not None
    assert result.plan.route == "fire_origin"
    assert result.sources
    assert result.rewritten_queries == result.plan.search_queries
    assert "起火点判断助手" in llm_mock.generate_answer.await_args.kwargs["system_prompt"]
    assert "### 参考来源" in result.answer
