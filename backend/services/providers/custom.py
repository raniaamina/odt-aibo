import httpx
from typing import AsyncIterator
from openai import AsyncOpenAI
from .base import BaseLLMProvider

class CustomProvider(BaseLLMProvider):
    def __init__(self, base_url: str, api_key: str, model: str):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.default_model = model

    async def list_models(self) -> list[str]:
        async with httpx.AsyncClient(timeout=8) as client:
            r = await client.get(
                f"{self.base_url}/models",
                headers={"Authorization": f"Bearer {self.api_key or 'none'}"},
            )
            r.raise_for_status()
            data = r.json()
            ids = [m["id"] for m in data.get("data", [])]
            return sorted(ids) if ids else [self.default_model]

    async def health_check(self) -> bool:
        try:
            async with httpx.AsyncClient(timeout=3) as client:
                r = await client.get(
                    f"{self.base_url}/models",
                    headers={"Authorization": f"Bearer {self.api_key or 'none'}"},
                )
                return r.status_code < 500
        except Exception:
            return False

    def _client(self) -> AsyncOpenAI:
        return AsyncOpenAI(base_url=self.base_url, api_key=self.api_key or "none")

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
