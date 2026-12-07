import httpx
from typing import AsyncIterator
from openai import AsyncOpenAI
from .base import BaseLLMProvider

class OpenAIProvider(BaseLLMProvider):
    BASE_URL = "https://api.openai.com/v1"

    def __init__(self, api_key: str, model: str = "gpt-4o"):
        self.api_key = api_key
        self.default_model = model

    async def list_models(self) -> list[str]:
        async with httpx.AsyncClient(timeout=8) as client:
            r = await client.get(
                f"{self.BASE_URL}/models",
                headers={"Authorization": f"Bearer {self.api_key}"},
            )
            r.raise_for_status()
            ids = [m["id"] for m in r.json().get("data", [])]
            chat = [m for m in ids if m.startswith(("gpt-", "o1", "o3", "o4", "chatgpt-"))]
            return sorted(chat) or sorted(ids)

    async def health_check(self) -> bool:
        try:
            async with httpx.AsyncClient(timeout=3) as client:
                r = await client.get(
                    f"{self.BASE_URL}/models",
                    headers={"Authorization": f"Bearer {self.api_key}"},
                )
                return r.status_code == 200
        except Exception:
            return False

    def _client(self) -> AsyncOpenAI:
        return AsyncOpenAI(api_key=self.api_key)

    async def translate(self, system_prompt: str, text: str, model: str) -> str:
        r = await self._client().chat.completions.create(
            model=model or self.default_model,
            messages=[{"role": "system", "content": system_prompt},
                      {"role": "user", "content": text}],
        )
        return r.choices[0].message.content or ""

    async def stream_translate(
        self, system_prompt: str, text: str, model: str
    ) -> AsyncIterator[str]:
        stream = await self._client().chat.completions.create(
            model=model or self.default_model,
            messages=[{"role": "system", "content": system_prompt},
                      {"role": "user", "content": text}],
            stream=True,
        )
        async for chunk in stream:
            delta = chunk.choices[0].delta.content
            if delta:
                yield delta
