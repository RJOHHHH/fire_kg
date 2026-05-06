import logging
from app.config import settings
from app.core.llm_client import OpenAILLMClient

logger = logging.getLogger(__name__)


class EmbeddingService:
    """向量化服务 — 优先用 API，失败回退到本地模型"""

    def __init__(self, llm_client: OpenAILLMClient | None = None):
        self._llm_client = llm_client
        self._local_model = None

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        # DeepSeek 等无 embedding API 的 provider 直接走本地模型
        use_api = (
            self._llm_client
            and settings.llm_api_key
            and settings.llm_embedding_model != "local"
            and settings.llm_provider not in ("deepseek",)
        )
        if use_api:
            try:
                return await self._llm_client.embed(texts)
            except Exception as e:
                logger.warning(f"API embedding 失败，回退到本地模型: {e}")
        return await self._embed_local(texts)

    async def embed_query(self, query: str) -> list[float]:
        results = await self.embed_texts([query])
        return results[0]

    async def _embed_local(self, texts: list[str]) -> list[list[float]]:
        import asyncio
        if self._local_model is None:
            from sentence_transformers import SentenceTransformer
            self._local_model = await asyncio.to_thread(
                SentenceTransformer, "BAAI/bge-small-zh-v1.5"
            )
            logger.info("已加载本地 embedding 模型: BAAI/bge-small-zh-v1.5")
        embeddings = await asyncio.to_thread(
            self._local_model.encode, texts, normalize_embeddings=True
        )
        return embeddings.tolist()
