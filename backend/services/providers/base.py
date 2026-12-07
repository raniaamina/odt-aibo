from abc import ABC, abstractmethod
from typing import AsyncIterator

class BaseLLMProvider(ABC):
    @abstractmethod
    async def health_check(self) -> bool:
        """Return True if the provider endpoint / credentials appear reachable."""
        ...

    @abstractmethod
    async def list_models(self) -> list[str]:
        """Return available model IDs."""
        ...

    @abstractmethod
    async def translate(self, system_prompt: str, text: str, model: str) -> str:
        """Return complete translation string."""
        ...

    @abstractmethod
    async def stream_translate(
        self, system_prompt: str, text: str, model: str
    ) -> AsyncIterator[str]:
        """Yield translation tokens as they arrive."""
        ...
