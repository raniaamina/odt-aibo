import httpx
from typing import AsyncIterator
from google import genai
from google.genai import types
from .base import BaseLLMProvider


class GoogleAIProvider(BaseLLMProvider):
    BASE_URL = "https://generativelanguage.googleapis.com/v1beta"

    def __init__(self, api_key: str, model: str = "gemini-2.0-flash"):
        self.api_key = api_key
        self.default_model = model
        self._client = genai.Client(api_key=api_key)

    async def list_models(self) -> list[str]:
        async with httpx.AsyncClient(timeout=8) as client:
            r = await client.get(f"{self.BASE_URL}/models", params={"key": self.api_key})
            r.raise_for_status()
            models = []
            for m in r.json().get("models", []):
                if "generateContent" in m.get("supportedGenerationMethods", []):
                    name = m["name"].removeprefix("models/")
                    models.append(name)
            return sorted(models)

    async def health_check(self) -> bool:
        try:
            async with httpx.AsyncClient(timeout=3) as client:
                r = await client.get(f"{self.BASE_URL}/models", params={"key": self.api_key})
                return r.status_code == 200
        except Exception:
            return False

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
