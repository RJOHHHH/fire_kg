import asyncio
from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class SearchResult:
    id: str
    score: float
    text: str
    metadata: dict = field(default_factory=dict)


class IVectorStore(ABC):
    """向量存储抽象接口 — Chroma / Milvus 统一接口"""

    @abstractmethod
    async def add(
        self,
        ids: list[str],
        vectors: list[list[float]],
        metadata: list[dict],
        documents: list[str],
    ) -> None:
        """批量插入向量"""

    @abstractmethod
    async def search(
        self,
        query_vector: list[float],
        top_k: int = 5,
        filter: dict | None = None,
    ) -> list[SearchResult]:
        """向量相似度检索"""

    @abstractmethod
    async def delete(self, ids: list[str]) -> None:
        """按 ID 删除向量"""

    @abstractmethod
    async def delete_by_filter(self, filter: dict) -> None:
        """按条件删除 (如 doc_id)"""

    @abstractmethod
    async def get_by_filter(self, filter: dict, include: list[str] | None = None) -> list[SearchResult]:
        """按条件获取向量 (不做相似度搜索，直接按元数据过滤)"""

    @abstractmethod
    async def count(self) -> int:
        """向量总数"""


class ChromaVectorStore(IVectorStore):
    """Chroma 向量库实现 — 同步底层调用在 asyncio.to_thread 中执行"""

    def __init__(self, host: str = "localhost", port: int = 8001, persist_dir: str | None = None):
        self._host = host
        self._port = port
        self._persist_dir = persist_dir
        self._client = None
        self._collection = None
        self._lock = asyncio.Lock()

    async def _ensure_client(self):
        if self._client is not None:
            return
        async with self._lock:
            if self._client is not None:
                return
            import chromadb
            from chromadb.config import Settings as ChromaSettings

            try:
                if self._persist_dir:
                    client = await asyncio.to_thread(
                        chromadb.PersistentClient,
                        path=self._persist_dir,
                        settings=ChromaSettings(anonymized_telemetry=False),
                    )
                else:
                    client = await asyncio.to_thread(
                        chromadb.HttpClient,
                        host=self._host,
                        port=self._port,
                        settings=ChromaSettings(anonymized_telemetry=False),
                    )
                collection = await asyncio.to_thread(
                    client.get_or_create_collection, "fire_explosion_kb"
                )
                self._client = client
                self._collection = collection
            except Exception:
                self._client = None
                self._collection = None
                raise

    async def add(
        self,
        ids: list[str],
        vectors: list[list[float]],
        metadata: list[dict],
        documents: list[str],
    ) -> None:
        await self._ensure_client()
        await asyncio.to_thread(
            self._collection.add,
            ids=ids,
            embeddings=vectors,
            metadatas=metadata,
            documents=documents,
        )

    async def search(
        self,
        query_vector: list[float],
        top_k: int = 5,
        filter: dict | None = None,
    ) -> list[SearchResult]:
        await self._ensure_client()
        where = filter or {}
        results = await asyncio.to_thread(
            self._collection.query,
            query_embeddings=[query_vector],
            n_results=top_k,
            where=where if where else None,
        )
        out = []
        ids = results["ids"][0]
        distances = results["distances"][0]
        docs = results["documents"][0]
        metas = results["metadatas"][0]
        for i, cid in enumerate(ids):
            out.append(SearchResult(
                id=cid,
                score=1.0 - distances[i],
                text=docs[i] or "",
                metadata=metas[i] or {},
            ))
        return out

    async def delete(self, ids: list[str]) -> None:
        await self._ensure_client()
        await asyncio.to_thread(self._collection.delete, ids=ids)

    async def delete_by_filter(self, filter: dict) -> None:
        await self._ensure_client()
        await asyncio.to_thread(self._collection.delete, where=filter)

    async def get_by_filter(
        self, filter: dict, include: list[str] | None = None
    ) -> list[SearchResult]:
        await self._ensure_client()
        inc = include or ["documents", "metadatas"]
        results = await asyncio.to_thread(self._collection.get, where=filter, include=inc)
        out = []
        for i, cid in enumerate(results["ids"]):
            out.append(SearchResult(
                id=cid,
                score=0.0,
                text=results.get("documents", [""])[i] if results.get("documents") else "",
                metadata=results.get("metadatas", [{}])[i] if results.get("metadatas") else {},
            ))
        return out

    async def count(self) -> int:
        await self._ensure_client()
        return await asyncio.to_thread(self._collection.count)

    async def close(self) -> None:
        if self._client is None:
            return
        client = self._client
        self._client = None
        self._collection = None
        close = getattr(client, "close", None)
        if close:
            await asyncio.to_thread(close)
