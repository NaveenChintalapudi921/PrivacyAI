from .azure_openai_provider import AzureOpenAIProvider
from .base import BaseLLMProvider
from .claude_provider import ClaudeProvider
from .custom_provider import CustomOpenAICompatibleProvider
from .exceptions import ProviderValidationError
from .gemini_provider import GeminiProvider
from .ollama_provider import OllamaProvider
from .openai_provider import OpenAIProvider
from .schemas import ProviderType


class ProviderRegistry:
    _ADAPTERS: dict[str, type[BaseLLMProvider]] = {
        ProviderType.OPENAI.value: OpenAIProvider,
        ProviderType.AZURE_OPENAI.value: AzureOpenAIProvider,
        ProviderType.GEMINI.value: GeminiProvider,
        ProviderType.CLAUDE.value: ClaudeProvider,
        ProviderType.OLLAMA.value: OllamaProvider,
        ProviderType.CUSTOM.value: CustomOpenAICompatibleProvider,
    }

    @classmethod
    def get_adapter_class(cls, provider_type: str) -> type[BaseLLMProvider]:
        key = (provider_type or '').strip().lower()
        if key not in cls._ADAPTERS:
            raise ProviderValidationError(f'Unsupported provider type: {provider_type}')
        return cls._ADAPTERS[key]

    @classmethod
    def create(cls, provider_type: str, **kwargs) -> BaseLLMProvider:
        adapter_cls = cls.get_adapter_class(provider_type)
        return adapter_cls(**kwargs)

    @classmethod
    def supported_types(cls) -> list[str]:
        return list(cls._ADAPTERS.keys())
