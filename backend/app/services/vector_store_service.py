import logging
from app.core.vector_store import IVectorStore, SearchResult
from app.models.document import Chunk

logger = logging.getLogger(__name__)


class VectorStoreService:
    """向量存储服务 — 封装 Chroma 操作"""

    def __init__(self, store: IVectorStore):
        self._store = store

    async def index_chunks(
        self,
        chunks: list[Chunk],
        embeddings: list[list[float]],
        doc_id: str,
    ) -> None:
        if not chunks:
            return
        ids = [c.id for c in chunks]
        metadata = [
            {
                "doc_id": doc_id,
                "chunk_index": c.chunk_index,
                "page_num": c.page_num or 0,
                **c.metadata,
            }
            for c in chunks
        ]
        documents = [c.text for c in chunks]
        await self._store.add(ids=ids, vectors=embeddings, metadata=metadata, documents=documents)
        logger.info(f"向量库入库: doc_id={doc_id}, chunks={len(chunks)}")

    async def search(
        self,
        query_embedding: list[float],
        top_k: int = 5,
        doc_ids: list[str] | None = None,
    ) -> list[SearchResult]:
        filter_dict = None
        if doc_ids:
            filter_dict = {"doc_id": {"$in": doc_ids}}
        return await self._store.search(query_embedding, top_k=top_k, filter=filter_dict)

    async def delete_by_doc_id(self, doc_id: str) -> None:
        await self._store.delete_by_filter({"doc_id": doc_id})
        logger.info(f"向量库删除: doc_id={doc_id}")

    async def get_chunks_by_doc_id(self, doc_id: str) -> list[dict]:
        """获取某个文档的所有 chunk 详情"""
        results = await self._store.get_by_filter({"doc_id": doc_id})
        return [
            {
                "chunk_id": r.id,
                "text": r.text,
                "chunk_index": r.metadata.get("chunk_index", 0),
                "page_num": r.metadata.get("page_num"),
                "section_title": r.metadata.get("section_title", ""),
                "strategy": r.metadata.get("strategy", ""),
            }
            for r in results
        ]

    async def count(self) -> int:
        return await self._store.count()
