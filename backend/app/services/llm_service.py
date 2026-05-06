import json
import logging
from app.core.llm_client import ILLMClient, Message
from app.core.prompts import (
    ENTITY_EXTRACTION_PROMPT,
    RELATION_EXTRACTION_PROMPT,
    QA_SYSTEM_PROMPT,
    QUERY_REWRITE_PROMPT,
)

logger = logging.getLogger(__name__)


class LLMService:
    """LLM 调用服务 — 封装常见调用模式"""

    def __init__(self, client: ILLMClient):
        self._client = client

    async def chat(
        self,
        messages: list[dict],
        temperature: float = 0.0,
        max_tokens: int = 2048,
    ) -> str:
        msgs = [Message(role=m["role"], content=m["content"]) for m in messages]
        resp = await self._client.chat(msgs, temperature=temperature, max_tokens=max_tokens)
        return resp.content

    async def extract_entities(self, text: str) -> list[dict]:
        prompt = ENTITY_EXTRACTION_PROMPT.format(text=text)
        response = await self.chat(
            messages=[{"role": "user", "content": prompt}],
            temperature=0.0,
        )
        return self._parse_json_response(response)

    async def extract_relations(self, text: str, entities: list[dict]) -> list[dict]:
        prompt = RELATION_EXTRACTION_PROMPT.format(
            text=text,
            entities=json.dumps(entities, ensure_ascii=False),
        )
        response = await self.chat(
            messages=[{"role": "user", "content": prompt}],
            temperature=0.0,
        )
        return self._parse_json_response(response)

    async def rewrite_query(self, question: str, max_queries: int = 3) -> list[str]:
        prompt = QUERY_REWRITE_PROMPT.format(question=question, max_queries=max_queries)
        response = await self.chat(
            messages=[{"role": "user", "content": prompt}],
            temperature=0.0,
            max_tokens=512,
        )
        raw_items = self._parse_json_response(response)
        queries: list[str] = []
        for item in raw_items:
            if isinstance(item, str):
                value = item
            elif isinstance(item, dict):
                value = str(item.get("query") or item.get("text") or "")
            else:
                value = ""
            value = " ".join(value.split())
            if value and value not in queries:
                queries.append(value)
        return queries[:max_queries]

    async def generate_answer(
        self,
        question: str,
        context: str,
        entities: list[str],
        chat_history: list[dict] | None = None,
        system_prompt: str | None = None,
    ) -> tuple[str, str]:
        prompt = system_prompt or QA_SYSTEM_PROMPT.format(
            context=context,
            entities=", ".join(entities) if entities else "无",
        )
        messages = [{"role": "system", "content": prompt}]
        if chat_history:
            messages.extend(chat_history)
        messages.append({"role": "user", "content": question})
        msgs = [Message(role=m["role"], content=m["content"]) for m in messages]
        resp = await self._client.chat(msgs, temperature=0.0, max_tokens=2048)
        return resp.content, resp.model

    def _parse_json_response(self, text: str) -> list[dict]:
        text = text.strip()
        # 去掉可能的 markdown 代码块包裹
        if text.startswith("```"):
            lines = text.split("\n")
            text = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:])
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            # LLM sometimes outputs reasoning text before the JSON array — extract the array
            start = text.find("[")
            end = text.rfind("]")
            if start != -1 and end != -1 and end > start:
                try:
                    return json.loads(text[start:end + 1])
                except json.JSONDecodeError:
                    pass
            logger.warning(f"JSON 解析失败，原始响应: {text[:500]}")
            return []
