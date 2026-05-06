import pytest

from app.core.evaluation_store import EvaluationStore
from app.models.evaluation import EvalCaseItem


@pytest.mark.asyncio
async def test_evaluation_store_seeds_and_lists_cases(tmp_path):
    store = EvaluationStore(str(tmp_path / "eval.db"))
    defaults = [
        EvalCaseItem(
            id="case-1",
            question="液化石油气爆炸常见引火源？",
            category="起火原因",
            expected_terms=["液化石油气", "明火"],
        )
    ]

    await store.init(defaults)
    cases = await store.list_cases()

    assert len(cases) == 1
    assert cases[0].id == "case-1"
    assert cases[0].expected_terms == ["液化石油气", "明火"]


@pytest.mark.asyncio
async def test_evaluation_store_upserts_deletes_and_imports(tmp_path):
    store = EvaluationStore(str(tmp_path / "eval.db"))
    await store.init()

    await store.upsert_case(
        EvalCaseItem(
            id="case-1",
            question="旧问题",
            expected_terms=["旧"],
        )
    )
    await store.upsert_case(
        EvalCaseItem(
            id="case-1",
            question="新问题",
            expected_terms=["新"],
            expected_answer_terms=["答案"],
        )
    )

    case = await store.get_case("case-1")
    assert case is not None
    assert case.question == "新问题"
    assert case.expected_answer_terms == ["答案"]

    result = await store.import_cases(
        [
            EvalCaseItem(id="case-1", question="跳过", expected_terms=["skip"]),
            EvalCaseItem(id="case-2", question="新增", expected_terms=["add"]),
        ],
        overwrite=False,
    )
    assert result == {"imported": 1, "skipped": 1}
    assert (await store.get_case("case-1")).question == "新问题"
    assert (await store.get_case("case-2")).question == "新增"

    assert await store.delete_case("case-1") is True
    assert await store.get_case("case-1") is None
