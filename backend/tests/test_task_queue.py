from unittest.mock import AsyncMock

import pytest

from app.services.task_queue import IngestTaskQueue


@pytest.mark.asyncio
async def test_task_queue_runs_enqueued_job():
    store = AsyncMock()
    runner = AsyncMock()
    queue = IngestTaskQueue(store=store, worker_count=1, maxsize=10)

    await queue.start(runner, recover=False)
    await queue.enqueue("doc-1", "task-1")
    await queue.join()
    await queue.stop()

    runner.assert_awaited_once_with("doc-1", "task-1", False)


@pytest.mark.asyncio
async def test_task_queue_recovers_running_task_with_cleanup_flag():
    store = AsyncMock()
    store.list_recoverable_tasks.return_value = [
        {"doc_id": "doc-1", "task_id": "task-1", "status": "running"},
        {"doc_id": "doc-2", "task_id": "task-2", "status": "pending"},
    ]
    runner = AsyncMock()
    queue = IngestTaskQueue(store=store, worker_count=1, maxsize=10)

    recovered = await queue.start(runner, recover=True)
    await queue.join()
    await queue.stop()

    assert recovered == 2
    runner.assert_any_await("doc-1", "task-1", True)
    runner.assert_any_await("doc-2", "task-2", False)
    assert store.append_task_log.await_count == 2


@pytest.mark.asyncio
async def test_task_queue_rejects_enqueue_before_start():
    store = AsyncMock()
    queue = IngestTaskQueue(store=store, worker_count=1, maxsize=10)

    with pytest.raises(RuntimeError, match="尚未启动"):
        await queue.enqueue("doc-1", "task-1")
