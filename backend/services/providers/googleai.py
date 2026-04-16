from typing import AsyncIterator
from google import genai
from google.genai import types
from .base import BaseLLMProvider


class GoogleAIProvider(BaseLLMProvider):
    def __init__(self, api_key: str, model: str = "gemini-2.0-flash"):
        self.api_key = api_key
        self.default_model = model
        self._client = genai.Client(api_key=api_key)

    async def list_models(self) -> list[str]:
        return ["gemini-2.0-flash", "gemini-1.5-pro", "gemini-1.5-flash"]

    async def translate(self, system_prompt: str, text: str, model: str) -> str:
        response = await self._client.aio.models.generate_content(
            model=model or self.default_model,
            contents=text,
            config=types.GenerateContentConfig(system_instruction=system_prompt),
        )
        return response.text or ""

    async def stream_translate(
        self, system_prompt: str, text: str, model: str
    ) -> AsyncIterator[str]:
        async for chunk in await self._client.aio.models.generate_content_stream(
            model=model or self.default_model,
            contents=text,
            config=types.GenerateContentConfig(system_instruction=system_prompt),
        ):
            if chunk.text:
                yield chunk.text
