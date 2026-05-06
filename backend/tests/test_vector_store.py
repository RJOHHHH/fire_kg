import pytest

from app.core.vector_store import ChromaVectorStore


class DummyCollection:
    def __init__(self):
        self.calls = []

    def add(self, **kwargs):
        self.calls.append(("add", kwargs))

    def query(self, **kwargs):
        self.calls.append(("query", kwargs))
        return {
            "ids": [["chunk-1"]],
            "distances": [[0.2]],
            "documents": [["text-1"]],
            "metadatas": [[{"doc_id": "doc-1"}]],
        }

    def delete(self, **kwargs):
        self.calls.append(("delete", kwargs))

    def get(self, **kwargs):
        self.calls.append(("get", kwargs))
        return {
            "ids": ["chunk-1"],
            "documents": ["text-1"],
            "metadatas": [{"doc_id": "doc-1"}],
        }

    def count(self):
        self.calls.append(("count", {}))
        return 7


@pytest.mark.asyncio
async def test_vector_store_runs_collection_operations():
    store = ChromaVectorStore()
    store._client = object()
    store._collection = DummyCollection()

    await store.add(["chunk-1"], [[0.1, 0.2]], [{"doc_id": "doc-1"}], ["text-1"])
    results = await store.search([0.1, 0.2], top_k=1, filter={"doc_id": "doc-1"})
    await store.delete(["chunk-1"])
    await store.delete_by_filter({"doc_id": "doc-1"})
    filtered = await store.get_by_filter({"doc_id": "doc-1"})
    total = await store.count()

    assert [name for name, _ in store._collection.calls] == ["add", "query", "delete", "delete", "get", "count"]
    assert results[0].id == "chunk-1"
    assert results[0].score == pytest.approx(0.8)
    assert filtered[0].metadata["doc_id"] == "doc-1"
    assert total == 7
