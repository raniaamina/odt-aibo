from typing import AsyncIterator
import anthropic as sdk
from .base import BaseLLMProvider

class AnthropicProvider(BaseLLMProvider):
    def __init__(self, api_key: str, model: str = "claude-sonnet-4-6"):
        self.api_key = api_key
        self.default_model = model

    async def list_models(self) -> list[str]:
        return ["claude-opus-4-6", "claude-sonnet-4-6", "claude-haiku-4-5-20251001"]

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
