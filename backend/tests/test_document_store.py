"""Unit tests for DocumentStore — SQLite metadata storage layer."""

import os
import uuid
import pytest
import pytest_asyncio

from app.core.document_store import DocumentStore, _now


@pytest_asyncio.fixture
async def store(tmp_path):
    db = DocumentStore(os.path.join(tmp_path, "test.db"))
    await db.init()
    yield db
    # cleanup
    try:
        os.remove(os.path.join(tmp_path, "test.db"))
    except Exception:
        pass


def _make_doc(**overrides):
    return {
        "doc_id": uuid.uuid4().hex[:16],
        "filename": "test_report.pdf",
        "original_filename": "爆炸事故报告.pdf",
        "file_type": "pdf",
        "file_size": 102400,
        "file_hash": "abc123def456",
        "storage_path": "/tmp/uploads/a1b2_test_report.pdf",
        **overrides,
    }


def _make_task(doc_id, **overrides):
    return {
        "task_id": uuid.uuid4().hex[:12],
        "doc_id": doc_id,
        "task_type": "ingest",
        "status": "pending",
        **overrides,
    }


@pytest.mark.asyncio
async def test_insert_and_get_document(store):
    doc = _make_doc()
    await store.insert_document(doc)

    result = await store.get_document(doc["doc_id"])
    assert result is not None
    assert result["doc_id"] == doc["doc_id"]
    assert result["original_filename"] == "爆炸事故报告.pdf"
    assert result["file_type"] == "pdf"
    assert result["status"] == "uploaded"
    assert result["file_hash"] == "abc123def456"
    assert result["metadata"] == {}


@pytest.mark.asyncio
async def test_document_hash_dedup(store):
    doc1 = _make_doc(file_hash="samehash", doc_id="doc001")
    await store.insert_document(doc1)

    duplicate = await store.get_document_by_hash("samehash")
    assert duplicate is not None
    assert duplicate["doc_id"] == "doc001"

    missing = await store.get_document_by_hash("nohash")
    assert missing is None


@pytest.mark.asyncio
async def test_hash_skips_deleted(store):
    doc = _make_doc(file_hash="delhash", doc_id="doc_del")
    await store.insert_document(doc)
    await store.soft_delete_document("doc_del")

    result = await store.get_document_by_hash("delhash")
    assert result is None


@pytest.mark.asyncio
async def test_update_status_and_progress(store):
    doc = _make_doc(doc_id="status_test")
    await store.insert_document(doc)

    await store.update_status("status_test", "parsing", progress=0.1, current_step="parsing")
    result = await store.get_document("status_test")
    assert result["status"] == "parsing"
    assert result["progress"] == 0.1
    assert result["current_step"] == "parsing"

    await store.update_status("status_test", "completed", progress=1.0,
                              chunk_count=15, entity_count=42, relation_count=56)
    result = await store.get_document("status_test")
    assert result["status"] == "completed"
    assert result["chunk_count"] == 15
    assert result["entity_count"] == 42
    assert result["relation_count"] == 56
    assert result["processed_at"] is not None


@pytest.mark.asyncio
async def test_update_status_failed(store):
    doc = _make_doc(doc_id="fail_test")
    await store.insert_document(doc)

    await store.update_status("fail_test", "failed", error_message="PDF 解析失败：文件损坏")
    result = await store.get_document("fail_test")
    assert result["status"] == "failed"
    assert result["error_message"] == "PDF 解析失败：文件损坏"


@pytest.mark.asyncio
async def test_soft_delete(store):
    doc = _make_doc(doc_id="todel")
    await store.insert_document(doc)
    await store.soft_delete_document("todel")

    result = await store.get_document("todel")
    assert result["status"] == "deleted"
    assert result["deleted_at"] is not None


@pytest.mark.asyncio
async def test_list_documents_pagination(store):
    for i in range(25):
        await store.insert_document(_make_doc(doc_id=f"list_{i:03d}"))

    items, total = await store.list_documents(page=1, size=10)
    assert len(items) == 10
    assert total == 25

    items2, _ = await store.list_documents(page=3, size=10)
    assert len(items2) == 5  # 25 items, page 3 = last 5


@pytest.mark.asyncio
async def test_list_excludes_deleted(store):
    await store.insert_document(_make_doc(doc_id="vis"))
    await store.insert_document(_make_doc(doc_id="hid"))
    await store.soft_delete_document("hid")

    items, total = await store.list_documents()
    assert total == 1
    assert items[0]["doc_id"] == "vis"


@pytest.mark.asyncio
async def test_create_and_get_task(store):
    task = _make_task("doc_x", task_id="t001")
    await store.create_task(task)

    result = await store.get_latest_task("doc_x")
    assert result is not None
    assert result["task_id"] == "t001"
    assert result["status"] == "pending"
    assert result["logs"] == []


@pytest.mark.asyncio
async def test_update_task(store):
    task = _make_task("doc_y", task_id="t002")
    await store.create_task(task)

    await store.update_task("t002", "running", progress=0.5, started_at=_now())
    result = await store.get_latest_task("doc_y")
    assert result["status"] == "running"
    assert result["progress"] == 0.5

    await store.update_task("t002", "completed", progress=1.0)
    result = await store.get_latest_task("doc_y")
    assert result["status"] == "completed"
    assert result["finished_at"] is not None


@pytest.mark.asyncio
async def test_task_logging(store):
    task = _make_task("doc_z", task_id="t003")
    await store.create_task(task)

    await store.append_task_log("t003", "INFO", "开始解析文档")
    await store.append_task_log("t003", "WARNING", "检测到扫描页面")

    result = await store.get_latest_task("doc_z")
    assert len(result["logs"]) == 2
    assert result["logs"][0]["level"] == "INFO"
    assert result["logs"][1]["message"] == "检测到扫描页面"


@pytest.mark.asyncio
async def test_get_active_task_returns_pending_or_running(store):
    await store.insert_document(_make_doc(doc_id="active_doc"))
    await store.create_task(_make_task("active_doc", task_id="done_task", status="completed"))
    await store.create_task(_make_task("active_doc", task_id="pending_task", status="pending"))

    result = await store.get_active_task("active_doc")

    assert result is not None
    assert result["task_id"] == "pending_task"


@pytest.mark.asyncio
async def test_list_recoverable_tasks_excludes_finished_and_deleted_docs(store):
    await store.insert_document(_make_doc(doc_id="pending_doc", status="uploaded"))
    await store.insert_document(_make_doc(doc_id="running_doc", status="parsing"))
    await store.insert_document(_make_doc(doc_id="done_doc", status="completed"))
    await store.insert_document(_make_doc(doc_id="deleted_doc", status="uploaded"))
    await store.soft_delete_document("deleted_doc")

    await store.create_task(_make_task("pending_doc", task_id="pending_task", status="pending"))
    await store.create_task(_make_task("running_doc", task_id="running_task", status="running"))
    await store.create_task(_make_task("done_doc", task_id="done_task", status="running"))
    await store.create_task(_make_task("deleted_doc", task_id="deleted_task", status="pending"))

    results = await store.list_recoverable_tasks()

    assert [item["task_id"] for item in results] == ["pending_task", "running_task"]


@pytest.mark.asyncio
async def test_document_metadata_field(store):
    doc = _make_doc(doc_id="meta_test", metadata={
        "has_encoding_errors": True,
        "encoding_used": "gb18030",
        "suspected_scanned_pages": [1, 3, 5],
    })
    await store.insert_document(doc)

    result = await store.get_document("meta_test")
    assert result["metadata"]["has_encoding_errors"] is True
    assert result["metadata"]["encoding_used"] == "gb18030"
    assert result["metadata"]["suspected_scanned_pages"] == [1, 3, 5]


@pytest.mark.asyncio
async def test_update_metadata(store):
    await store.insert_document(_make_doc(doc_id="meta_update", metadata={"old": True}))

    await store.update_metadata("meta_update", {"parse_corrected": True, "char_count": 128})

    result = await store.get_document("meta_update")
    assert result["metadata"] == {"parse_corrected": True, "char_count": 128}
