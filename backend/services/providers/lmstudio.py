import httpx
from typing import AsyncIterator
from openai import AsyncOpenAI
from .base import BaseLLMProvider

class LMStudioProvider(BaseLLMProvider):
    def __init__(self, base_url: str = "http://localhost:1234", api_key: str = "lm-studio", model: str = ""):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key or "lm-studio"

    async def list_models(self) -> list[str]:
        # base_url may include /v1 suffix (OpenAI-compat path) — strip it to reach native API
        root = self.base_url.removesuffix("/v1")
        async with httpx.AsyncClient(timeout=5) as client:
            r = await client.get(f"{root}/api/v1/models")
            r.raise_for_status()
            return [m["key"] for m in r.json().get("models", []) if m.get("type") == "llm"]

    async def health_check(self) -> bool:
        root = self.base_url.removesuffix("/v1")
        try:
            async with httpx.AsyncClient(timeout=3) as client:
                r = await client.get(f"{root}/api/v1/models")
                return r.status_code < 500
        except Exception:
            return False

    def _client(self) -> AsyncOpenAI:
        return AsyncOpenAI(base_url=f"{self.base_url}/v1", api_key=self.api_key)

    async def translate(self, system_prompt: str, text: str, model: str) -> str:
        client = self._client()
        response = await client.chat.completions.create(
            model=model,
            messages=[{"role": "system", "content": system_prompt},
                      {"role": "user", "content": text}],
        )
        return response.choices[0].message.content or ""

    async def stream_translate(
        self, system_prompt: str, text: str, model: str
    ) -> AsyncIterator[str]:
        client = self._client()
        stream = await client.chat.completions.create(
            model=model,
            messages=[{"role": "system", "content": system_prompt},
                      {"role": "user", "content": text}],
            stream=True,
        )
        async for chunk in stream:
            delta = chunk.choices[0].delta.content
            if delta:
                yield delta
