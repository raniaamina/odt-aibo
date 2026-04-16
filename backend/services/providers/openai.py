from typing import AsyncIterator
from openai import AsyncOpenAI
from .base import BaseLLMProvider

class OpenAIProvider(BaseLLMProvider):
    def __init__(self, api_key: str, model: str = "gpt-4o"):
        self.api_key = api_key
        self.default_model = model

    async def list_models(self) -> list[str]:
        return ["gpt-4o", "gpt-4o-mini", "gpt-4-turbo", "gpt-3.5-turbo"]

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
