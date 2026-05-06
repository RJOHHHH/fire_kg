import pytest
from unittest.mock import AsyncMock

from app.models.document import Chunk
from app.services.parser_service import ParseResult
from app.services.document_service import DocumentService


@pytest.mark.asyncio
async def test_delete_document_raises_for_missing_doc():
    store = AsyncMock()
    store.get_document.return_value = None

    service = DocumentService(
        store=store,
        parser=AsyncMock(),
        chunker=AsyncMock(),
        embedding=AsyncMock(),
        vector_store=AsyncMock(),
        entity_extractor=AsyncMock(),
        relation_extractor=AsyncMock(),
        graph_service=AsyncMock(),
    )

    with pytest.raises(ValueError, match="文档不存在"):
        await service.delete_document("missing-doc")


@pytest.mark.asyncio
async def test_delete_document_raises_for_deleted_doc():
    store = AsyncMock()
    store.get_document.return_value = {"doc_id": "doc-1", "status": "deleted"}

    service = DocumentService(
        store=store,
        parser=AsyncMock(),
        chunker=AsyncMock(),
        embedding=AsyncMock(),
        vector_store=AsyncMock(),
        entity_extractor=AsyncMock(),
        relation_extractor=AsyncMock(),
        graph_service=AsyncMock(),
    )

    with pytest.raises(ValueError, match="文档已删除"):
        await service.delete_document("doc-1")


@pytest.mark.asyncio
async def test_delete_document_cleans_indexes_and_soft_deletes():
    store = AsyncMock()
    store.get_document.return_value = {"doc_id": "doc-1", "status": "completed"}

    vector_store = AsyncMock()
    vector_store.count.side_effect = [8, 5]

    graph_service = AsyncMock()
    graph_service.safe_delete_by_doc_id.return_value = {
        "deleted_relations": 3,
        "deleted_entities": 2,
    }

    service = DocumentService(
        store=store,
        parser=AsyncMock(),
        chunker=AsyncMock(),
        embedding=AsyncMock(),
        vector_store=vector_store,
        entity_extractor=AsyncMock(),
        relation_extractor=AsyncMock(),
        graph_service=graph_service,
    )

    result = await service.delete_document("doc-1")

    assert result == {
        "doc_id": "doc-1",
        "deleted_chunks": 3,
        "deleted_relations": 3,
        "deleted_entities": 2,
    }
    vector_store.delete_by_doc_id.assert_awaited_once_with("doc-1")
    graph_service.safe_delete_by_doc_id.assert_awaited_once_with("doc-1")
    store.soft_delete_document.assert_awaited_once_with("doc-1")


@pytest.mark.asyncio
async def test_process_creates_task_and_enqueues_it():
    store = AsyncMock()
    store.get_document.return_value = {"doc_id": "doc-1", "status": "uploaded"}
    store.get_active_task.return_value = None
    task_queue = AsyncMock()

    service = DocumentService(
        store=store,
        parser=AsyncMock(),
        chunker=AsyncMock(),
        embedding=AsyncMock(),
        vector_store=AsyncMock(),
        entity_extractor=AsyncMock(),
        relation_extractor=AsyncMock(),
        graph_service=AsyncMock(),
        task_queue=task_queue,
    )

    result = await service.process("doc-1")

    created_task = store.create_task.await_args.args[0]
    assert created_task["doc_id"] == "doc-1"
    assert created_task["status"] == "pending"
    task_queue.enqueue.assert_awaited_once_with("doc-1", created_task["task_id"])
    assert result["task_id"] == created_task["task_id"]


@pytest.mark.asyncio
async def test_process_persists_book_ingest_profile():
    store = AsyncMock()
    store.get_document.return_value = {"doc_id": "doc-1", "status": "uploaded", "metadata": {"case": "NFPA"}}
    store.get_active_task.return_value = None
    task_queue = AsyncMock()

    service = DocumentService(
        store=store,
        parser=AsyncMock(),
        chunker=AsyncMock(),
        embedding=AsyncMock(),
        vector_store=AsyncMock(),
        entity_extractor=AsyncMock(),
        relation_extractor=AsyncMock(),
        graph_service=AsyncMock(),
        task_queue=task_queue,
    )

    result = await service.process("doc-1", ingest_profile="book")

    assert result["ingest_profile"] == "book"
    assert result["build_graph"] is False
    updated_metadata = store.update_metadata.await_args.args[1]
    assert updated_metadata["case"] == "NFPA"
    assert updated_metadata["ingest_profile"] == "book"
    assert updated_metadata["document_kind"] == "book"
    assert updated_metadata["book_build_graph"] is False
    assert updated_metadata["graph_extraction_skipped"] is True


@pytest.mark.asyncio
async def test_process_book_can_enable_graph_extraction():
    store = AsyncMock()
    store.get_document.return_value = {"doc_id": "doc-1", "status": "uploaded", "metadata": {}}
    store.get_active_task.return_value = None
    task_queue = AsyncMock()

    service = DocumentService(
        store=store,
        parser=AsyncMock(),
        chunker=AsyncMock(),
        embedding=AsyncMock(),
        vector_store=AsyncMock(),
        entity_extractor=AsyncMock(),
        relation_extractor=AsyncMock(),
        graph_service=AsyncMock(),
        task_queue=task_queue,
    )

    result = await service.process("doc-1", ingest_profile="book", build_graph=True)

    assert result["build_graph"] is True
    updated_metadata = store.update_metadata.await_args.args[1]
    assert updated_metadata["book_build_graph"] is True
    assert updated_metadata["graph_extraction_skipped"] is False


@pytest.mark.asyncio
async def test_process_returns_existing_active_task():
    store = AsyncMock()
    store.get_document.return_value = {"doc_id": "doc-1", "status": "parsing"}
    store.get_active_task.return_value = {"task_id": "active-task"}
    task_queue = AsyncMock()

    service = DocumentService(
        store=store,
        parser=AsyncMock(),
        chunker=AsyncMock(),
        embedding=AsyncMock(),
        vector_store=AsyncMock(),
        entity_extractor=AsyncMock(),
        relation_extractor=AsyncMock(),
        graph_service=AsyncMock(),
        task_queue=task_queue,
    )

    result = await service.process("doc-1")

    assert result["task_id"] == "active-task"
    store.create_task.assert_not_awaited()
    task_queue.enqueue.assert_not_awaited()


@pytest.mark.asyncio
async def test_parse_preview_returns_text_and_chunk_preview(tmp_path, monkeypatch):
    monkeypatch.setattr("app.services.document_service.PARSED_DIR", str(tmp_path))
    store = AsyncMock()
    store.get_document.return_value = {
        "doc_id": "doc-1",
        "status": "uploaded",
        "storage_path": "/tmp/report.txt",
        "file_type": "txt",
        "original_filename": "report.txt",
        "filename": "report.txt",
    }
    parser = AsyncMock()
    parser.parse.return_value = ParseResult(
        text="第一段\n第二段",
        metadata={"encoding_used": "utf-8", "paragraphs": [{"text": "第一段", "level": None}]},
        warnings=[],
    )
    chunker = AsyncMock()
    chunker.chunk.return_value = [
        Chunk(id="c1", text="第一段", doc_id="doc-1", chunk_index=0, token_count=3),
        Chunk(id="c2", text="第二段", doc_id="doc-1", chunk_index=1, token_count=3),
    ]

    service = DocumentService(
        store=store,
        parser=parser,
        chunker=chunker,
        embedding=AsyncMock(),
        vector_store=AsyncMock(),
        entity_extractor=AsyncMock(),
        relation_extractor=AsyncMock(),
        graph_service=AsyncMock(),
    )

    result = await service.get_parse_preview("doc-1")

    assert result["text"] == "第一段\n第二段"
    assert result["chunk_count"] == 2
    assert result["chunks_preview"][0]["text"] == "第一段"
    assert "paragraphs" not in result["metadata"]
    parser.parse.assert_awaited_once_with("/tmp/report.txt", "txt")


@pytest.mark.asyncio
async def test_save_parse_correction_persists_manual_artifact(tmp_path, monkeypatch):
    monkeypatch.setattr("app.services.document_service.PARSED_DIR", str(tmp_path))
    store = AsyncMock()
    store.get_document.return_value = {
        "doc_id": "doc-1",
        "status": "uploaded",
        "metadata": {"case": "A"},
    }
    store.get_active_task.return_value = None

    service = DocumentService(
        store=store,
        parser=AsyncMock(),
        chunker=AsyncMock(),
        embedding=AsyncMock(),
        vector_store=AsyncMock(),
        entity_extractor=AsyncMock(),
        relation_extractor=AsyncMock(),
        graph_service=AsyncMock(),
    )

    result = await service.save_parse_correction("doc-1", "修正后的文本", note="修正页眉")

    assert result["manual"] is True
    assert result["char_count"] == len("修正后的文本")
    updated_metadata = store.update_metadata.await_args.args[1]
    assert updated_metadata["case"] == "A"
    assert updated_metadata["parse_corrected"] is True

    artifact = service._load_parse_artifact("doc-1")
    assert artifact["manual"] is True
    assert artifact["text"] == "修正后的文本"


@pytest.mark.asyncio
async def test_ingest_prefers_manual_parse_correction(tmp_path, monkeypatch):
    monkeypatch.setattr("app.services.document_service.PARSED_DIR", str(tmp_path))
    store = AsyncMock()
    store.append_task_log = AsyncMock()
    parser = AsyncMock()

    service = DocumentService(
        store=store,
        parser=parser,
        chunker=AsyncMock(),
        embedding=AsyncMock(),
        vector_store=AsyncMock(),
        entity_extractor=AsyncMock(),
        relation_extractor=AsyncMock(),
        graph_service=AsyncMock(),
    )
    service._save_parse_artifact(
        "doc-1",
        text="人工修正文",
        source="manual",
        metadata={"correction_note": "OCR"},
        manual=True,
    )

    result = await service._get_ingest_parse_result(
        {"doc_id": "doc-1", "storage_path": "/tmp/raw.txt", "file_type": "txt"},
        "task-1",
    )

    assert result.text == "人工修正文"
    assert result.metadata["correction_note"] == "OCR"
    parser.parse.assert_not_awaited()


@pytest.mark.asyncio
async def test_book_ingest_skips_graph_extraction():
    store = AsyncMock()
    store.get_document.return_value = {
        "doc_id": "doc-1",
        "status": "uploaded",
        "original_filename": "NFPA 921 chapter 9.pdf",
        "storage_path": "/tmp/book.pdf",
        "file_type": "pdf",
        "metadata": {"ingest_profile": "book"},
    }
    parser = AsyncMock()
    parser.parse.return_value = ParseResult(
        text="ELECTRICITY AND FIRE\nArc mapping can be used in origin analysis.",
        metadata={"total_pages": 1},
        warnings=[],
    )
    chunk = Chunk(
        id="chunk-1",
        text="ELECTRICITY AND FIRE",
        doc_id="doc-1",
        chunk_index=0,
        token_count=3,
    )
    chunker = AsyncMock()
    chunker.chunk.return_value = [chunk]
    embedding = AsyncMock()
    embedding.embed_texts.return_value = [[0.1, 0.2]]
    vector_store = AsyncMock()
    entity_extractor = AsyncMock()
    relation_extractor = AsyncMock()
    graph_service = AsyncMock()

    service = DocumentService(
        store=store,
        parser=parser,
        chunker=chunker,
        embedding=embedding,
        vector_store=vector_store,
        entity_extractor=entity_extractor,
        relation_extractor=relation_extractor,
        graph_service=graph_service,
    )

    await service._run_ingest_pipeline("doc-1", "task-1")

    vector_store.index_chunks.assert_awaited_once_with([chunk], [[0.1, 0.2]], "doc-1")
    entity_extractor.extract.assert_not_awaited()
    relation_extractor.extract.assert_not_awaited()
    graph_service.upsert_entities.assert_not_awaited()
    graph_service.upsert_relations.assert_not_awaited()

    completed_calls = [
        call for call in store.update_status.await_args_list
        if call.args[1] == "completed"
    ]
    assert completed_calls
    assert completed_calls[-1].kwargs["chunk_count"] == 1
    assert completed_calls[-1].kwargs["entity_count"] == 0
    assert completed_calls[-1].kwargs["relation_count"] == 0


@pytest.mark.asyncio
async def test_book_ingest_with_graph_runs_extractors():
    store = AsyncMock()
    store.get_document.return_value = {
        "doc_id": "doc-1",
        "status": "uploaded",
        "original_filename": "NFPA 921 chapter 9.pdf",
        "storage_path": "/tmp/book.pdf",
        "file_type": "pdf",
        "metadata": {"ingest_profile": "book", "book_build_graph": True},
    }
    parser = AsyncMock()
    parser.parse.return_value = ParseResult(
        text="ELECTRICITY AND FIRE\nArc mapping can be used in origin analysis.",
        metadata={"total_pages": 1},
        warnings=[],
    )
    chunk = Chunk(
        id="chunk-1",
        text="ELECTRICITY AND FIRE",
        doc_id="doc-1",
        chunk_index=0,
        token_count=3,
    )
    chunker = AsyncMock()
    chunker.chunk.return_value = [chunk]
    embedding = AsyncMock()
    embedding.embed_texts.return_value = [[0.1, 0.2]]
    vector_store = AsyncMock()
    entity_extractor = AsyncMock()
    entity_extractor.extract.return_value = []
    relation_extractor = AsyncMock()
    relation_extractor.extract.return_value = []
    graph_service = AsyncMock()

    service = DocumentService(
        store=store,
        parser=parser,
        chunker=chunker,
        embedding=embedding,
        vector_store=vector_store,
        entity_extractor=entity_extractor,
        relation_extractor=relation_extractor,
        graph_service=graph_service,
    )

    await service._run_ingest_pipeline("doc-1", "task-1")

    entity_extractor.extract.assert_awaited_once()
    relation_extractor.extract.assert_awaited_once()
    graph_service.upsert_entities.assert_awaited_once_with([], "doc-1")
    graph_service.upsert_relations.assert_awaited_once_with([], "doc-1")
