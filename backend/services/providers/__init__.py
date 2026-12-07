import inspect

from .base import BaseLLMProvider
from .lmstudio import LMStudioProvider
from .ollama import OllamaProvider
from .openai import OpenAIProvider
from .anthropic import AnthropicProvider
from .openrouter import OpenRouterProvider
from .googleai import GoogleAIProvider
from .custom import CustomProvider

PROVIDER_CLASSES = {
    "lmstudio": LMStudioProvider,
    "ollama": OllamaProvider,
    "openai": OpenAIProvider,
    "anthropic": AnthropicProvider,
    "openrouter": OpenRouterProvider,
    "googleai": GoogleAIProvider,
    "custom": CustomProvider,
}

def build_provider(config: dict) -> BaseLLMProvider:
    """Instantiate a provider from a settings dict entry."""
    kind = config["type"]
    if kind not in PROVIDER_CLASSES:
        raise ValueError(f"Unknown provider type: {kind!r}. Valid types: {list(PROVIDER_CLASSES)}")
    cls = PROVIDER_CLASSES[kind]
    sig = inspect.signature(cls.__init__)
    accepted = set(sig.parameters.keys()) - {"self"}
    kwargs = {k: v for k, v in config.items() if k in accepted}
    return cls(**kwargs)
