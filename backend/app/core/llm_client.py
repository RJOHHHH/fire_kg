from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class Message:
    role: str  # system | user | assistant
    content: str


@dataclass
class ChatResponse:
    content: str
    model: str = ""
    usage: dict = field(default_factory=dict)


class ILLMClient(ABC):
    """LLM 调用抽象接口 — 支持 DeepSeek / OpenAI / Ollama / vLLM"""

    @abstractmethod
    async def chat(
        self,
        messages: list[Message],
        temperature: float = 0.0,
        max_tokens: int = 2048,
    ) -> ChatResponse:
        """对话补全"""

    @abstractmethod
    async def embed(self, texts: list[str]) -> list[list[float]]:
        """文本向量化"""


class OpenAILLMClient(ILLMClient):
    """OpenAI 兼容接口实现 (同时支持 DeepSeek / Ollama / vLLM)"""

    def __init__(
        self,
        base_url: str = "https://api.openai.com/v1",
        api_key: str = "",
        model: str = "gpt-4o",
        embedding_model: str = "text-embedding-3-small",
    ):
        self._base_url = base_url
        self._api_key = api_key
        self._model = model
        self._embedding_model = embedding_model
        self._client = None

    def _ensure_client(self):
        if self._client is not None:
            return
        from openai import AsyncOpenAI
        import httpx
        self._client = AsyncOpenAI(
            base_url=self._base_url,
            api_key=self._api_key,
            timeout=httpx.Timeout(connect=10.0, read=120.0, write=10.0, pool=10.0),
        )

    async def chat(
        self,
        messages: list[Message],
        temperature: float = 0.0,
        max_tokens: int = 2048,
    ) -> ChatResponse:
        self._ensure_client()
        response = await self._client.chat.completions.create(
            model=self._model,
            messages=[{"role": m.role, "content": m.content} for m in messages],
            temperature=temperature,
            max_tokens=max_tokens,
        )
        choice = response.choices[0]
        return ChatResponse(
            content=choice.message.content or "",
            model=response.model,
            usage={"prompt_tokens": response.usage.prompt_tokens if response.usage else 0,
                   "completion_tokens": response.usage.completion_tokens if response.usage else 0},
        )

    async def embed(self, texts: list[str]) -> list[list[float]]:
        self._ensure_client()
        response = await self._client.embeddings.create(
            model=self._embedding_model,
            input=texts,
        )
        return [d.embedding for d in response.data]
