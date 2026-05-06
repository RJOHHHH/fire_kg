"""Application-managed ingest task queue with SQLite-backed recovery."""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from app.core.document_store import DocumentStore

logger = logging.getLogger(__name__)

IngestRunner = Callable[[str, str, bool], Awaitable[None]]


@dataclass(frozen=True)
class IngestJob:
    doc_id: str
    task_id: str
    clean_before_run: bool = False


class IngestTaskQueue:
    """Bounded worker queue for document ingestion tasks.

    Task rows remain in SQLite. On startup, unfinished rows are re-enqueued so
    tasks that were pending/running during a process restart are not lost.
    """

    _STOP = IngestJob(doc_id="", task_id="__stop__")

    def __init__(
        self,
        store: DocumentStore,
        worker_count: int = 1,
        maxsize: int = 100,
    ):
        self._store = store
        self._worker_count = max(1, worker_count)
        self._queue: asyncio.Queue[IngestJob] = asyncio.Queue(maxsize=max(1, maxsize))
        self._workers: list[asyncio.Task] = []
        self._runner: IngestRunner | None = None
        self._queued_task_ids: set[str] = set()
        self._active_task_ids: set[str] = set()
        self._started = False
        self._lock = asyncio.Lock()

    @property
    def is_started(self) -> bool:
        return self._started

    async def start(self, runner: IngestRunner, recover: bool = True) -> int:
        """Start workers and optionally recover unfinished ingest tasks."""
        async with self._lock:
            if self._started:
                return 0
            self._runner = runner
            self._started = True
            self._workers = [
                asyncio.create_task(self._worker(i), name=f"ingest-worker-{i}")
                for i in range(self._worker_count)
            ]

        recovered = await self.recover_unfinished_tasks() if recover else 0
        logger.info("入库任务队列已启动: workers=%s, recovered=%s", self._worker_count, recovered)
        return recovered

    async def stop(self, timeout: float = 10.0) -> None:
        """Stop workers, cancelling long-running jobs after timeout.

        Cancelled jobs keep their SQLite task status as running, so the next
        startup can recover them and clean partial indexes before retrying.
        """
        async with self._lock:
            if not self._started:
                return
            self._started = False
            workers = list(self._workers)

        for _ in workers:
            await self._queue.put(self._STOP)

        try:
            await asyncio.wait_for(
                asyncio.gather(*workers, return_exceptions=True),
                timeout=timeout,
            )
        except asyncio.TimeoutError:
            logger.warning("入库任务队列关闭超时，取消仍在运行的 worker")
            for worker in workers:
                worker.cancel()
            await asyncio.gather(*workers, return_exceptions=True)
        finally:
            async with self._lock:
                self._workers.clear()
                self._runner = None
                self._queued_task_ids.clear()
                self._active_task_ids.clear()

    async def enqueue(self, doc_id: str, task_id: str, clean_before_run: bool = False) -> bool:
        """Enqueue an ingest task. Returns False if it is already queued/active."""
        async with self._lock:
            if not self._started or self._runner is None:
                raise RuntimeError("入库任务队列尚未启动")
            if task_id in self._queued_task_ids or task_id in self._active_task_ids:
                return False
            self._queued_task_ids.add(task_id)

        try:
            await self._queue.put(IngestJob(doc_id, task_id, clean_before_run))
            logger.info("入库任务已入队: task_id=%s doc_id=%s", task_id, doc_id)
            return True
        except Exception:
            async with self._lock:
                self._queued_task_ids.discard(task_id)
            raise

    async def recover_unfinished_tasks(self) -> int:
        tasks = await self._store.list_recoverable_tasks("ingest")
        recovered = 0
        for task in tasks:
            clean_before_run = task["status"] == "running"
            was_queued = await self.enqueue(
                doc_id=task["doc_id"],
                task_id=task["task_id"],
                clean_before_run=clean_before_run,
            )
            if was_queued:
                recovered += 1
                level = "WARNING" if clean_before_run else "INFO"
                await self._store.append_task_log(
                    task["task_id"],
                    level,
                    "服务启动时恢复未完成入库任务",
                )
        return recovered

    async def join(self) -> None:
        """Wait until the queue is drained. Intended for tests and maintenance."""
        await self._queue.join()

    async def _worker(self, worker_index: int) -> None:
        while True:
            job = await self._queue.get()
            try:
                if job.task_id == self._STOP.task_id:
                    return

                async with self._lock:
                    self._queued_task_ids.discard(job.task_id)
                    self._active_task_ids.add(job.task_id)

                if self._runner is None:
                    raise RuntimeError("入库任务 runner 未配置")

                logger.info("worker-%s 开始入库任务: task_id=%s", worker_index, job.task_id)
                await self._runner(job.doc_id, job.task_id, job.clean_before_run)
            except asyncio.CancelledError:
                logger.warning("worker-%s 被取消: task_id=%s", worker_index, job.task_id)
                raise
            except Exception as e:
                logger.exception("入库任务执行异常: task_id=%s", job.task_id)
                try:
                    await self._store.update_status(
                        job.doc_id,
                        "failed",
                        progress=0.0,
                        error_message=str(e),
                    )
                    await self._store.update_task(
                        job.task_id,
                        "failed",
                        progress=0.0,
                        error_message=str(e),
                    )
                    await self._store.append_task_log(job.task_id, "ERROR", f"任务队列执行失败: {e}")
                except Exception:
                    logger.exception("更新失败任务状态时出错: task_id=%s", job.task_id)
            finally:
                async with self._lock:
                    self._active_task_ids.discard(job.task_id)
                self._queue.task_done()
