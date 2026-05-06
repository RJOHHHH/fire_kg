import pytest
from types import SimpleNamespace
from unittest.mock import AsyncMock
from app.services.qa_service import QAService


@pytest.mark.asyncio
async def test_answer_empty_question():
    """测试空问题处理"""
    retrieval_mock = AsyncMock()
    llm_mock = AsyncMock()
    svc = QAService(retrieval=retrieval_mock, llm=llm_mock)

    retrieval_mock.hybrid_search.return_value = []
    llm_mock.generate_answer.return_value = ("暂无相关资料可供回答", "test-model")

    result = await svc.answer(question="", use_graph=True, top_k=5)
    assert "依据现有资料无法回答" in result.answer
    assert "### 证据不足" in result.answer
    assert len(result.sources) == 0
    llm_mock.generate_answer.assert_not_awaited()


@pytest.mark.asyncio
async def test_answer_rewrites_reference_section_from_used_citations():
    retrieval_mock = AsyncMock()
    llm_mock = AsyncMock()
    svc = QAService(retrieval=retrieval_mock, llm=llm_mock)

    retrieval_mock.hybrid_search.return_value = [
        SimpleNamespace(
            text="证据一",
            score=0.9,
            metadata={"doc_id": "doc-1", "filename": "A.pdf", "chunk_index": 0, "page_num": 2},
        ),
        SimpleNamespace(
            text="证据二",
            score=0.8,
            metadata={"doc_id": "doc-2", "filename": "B.pdf", "chunk_index": 1},
        ),
    ]
    llm_mock.generate_answer.return_value = (
        "### 结论\n- 可以回答。[2]\n\n### 依据\n- 证据来自第二条。[2]\n\n### 参考来源\n- [99] 假来源",
        "test-model",
    )

    result = await svc.answer(question="测试问题", use_graph=True, top_k=5)

    assert "### 参考来源" in result.answer
    assert "- [2] B.pdf / chunk 1" in result.answer
    assert "- [1] A.pdf / chunk 0 / page 2" not in result.answer
    assert "假来源" not in result.answer
    assert result.sources[0].citation_id == 1
    assert result.sources[0].chunk_text == "证据一"


@pytest.mark.asyncio
async def test_answer_adds_fallback_citation_to_uncited_claims():
    retrieval_mock = AsyncMock()
    llm_mock = AsyncMock()
    svc = QAService(retrieval=retrieval_mock, llm=llm_mock)

    retrieval_mock.hybrid_search.return_value = [
        SimpleNamespace(
            text="明火引燃液化石油气。",
            score=0.9,
            source="vector",
            metadata={"doc_id": "doc-1", "filename": "A.pdf", "chunk_index": 0},
        )
    ]
    llm_mock.generate_answer.return_value = (
        "### 结论\n- 明火可能引燃液化石油气。\n\n### 事实依据\n- 文档提到明火引燃液化石油气。",
        "test-model",
    )

    result = await svc.answer(question="测试问题", use_graph=True, top_k=5)

    assert "明火可能引燃液化石油气[1]。" in result.answer
    assert "文档提到明火引燃液化石油气[1]。" in result.answer
    assert "- [1] A.pdf / chunk 0" in result.answer
