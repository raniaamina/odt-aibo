import httpx
from typing import AsyncIterator
import anthropic as sdk
from .base import BaseLLMProvider

class AnthropicProvider(BaseLLMProvider):
    BASE_URL = "https://api.anthropic.com/v1"

    def __init__(self, api_key: str, model: str = "claude-sonnet-4-6"):
        self.api_key = api_key
        self.default_model = model

    def _headers(self) -> dict:
        return {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
        }

    async def list_models(self) -> list[str]:
        async with httpx.AsyncClient(timeout=8) as client:
            r = await client.get(f"{self.BASE_URL}/models", headers=self._headers())
            r.raise_for_status()
            return [m["id"] for m in r.json().get("data", [])]

    async def health_check(self) -> bool:
        try:
            async with httpx.AsyncClient(timeout=3) as client:
                r = await client.get(f"{self.BASE_URL}/models", headers=self._headers())
                return r.status_code == 200
        except Exception:
            return False

    def _client(self):
        return sdk.AsyncAnthropic(api_key=self.api_key)

    async def translate(self, system_prompt: str, text: str, model: str) -> str:
        r = await self._client().messages.create(
            model=model or self.default_model,
            max_tokens=2048,
            system=system_prompt,
            messages=[{"role": "user", "content": text}],
        )
        return r.content[0].text

    async def stream_translate(
        self, system_prompt: str, text: str, model: str
    ) -> AsyncIterator[str]:
        async with self._client().messages.stream(
            model=model or self.default_model,
            max_tokens=2048,
            system=system_prompt,
            messages=[{"role": "user", "content": text}],
        ) as stream:
            async for token in stream.text_stream:
                yield token
