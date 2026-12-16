from abc import ABC, abstractmethod
from collections.abc import Iterator

from .schemas import LLMRequest, LLMResponse, ModelInfo, ProviderHealth, TokenUsage


class BaseLLMProvider(ABC):
    provider_type: str = ''

    def __init__(
        self,
        *,
        base_url: str = '',
        model: str = '',
        api_key: str = '',
        timeout: int = 60,
        max_tokens: int = 1024,
        extra_headers: dict[str, str] | None = None,
    ):
        self.base_url = (base_url or '').rstrip('/')
        self.model = model
        self.api_key = api_key
        self.timeout = max(1, int(timeout or 60))
        self.max_tokens = max(1, int(max_tokens or 1024))
        self.extra_headers = dict(extra_headers or {})

    @abstractmethod
    def generate(self, request: LLMRequest) -> LLMResponse:
        raise NotImplementedError

    def generate_stream(self, request: LLMRequest) -> Iterator[str]:
        response = self.generate(request)
        if response.text:
            yield response.text

    @abstractmethod
    def health_check(self) -> ProviderHealth:
        raise NotImplementedError

    @abstractmethod
    def list_models(self) -> list[ModelInfo]:
        raise NotImplementedError

    def validate_configuration(self) -> None:
        if not self.model:
            from .exceptions import ProviderValidationError
            raise ProviderValidationError('Model identifier is required.')

    def estimate_usage(self, prompt: str, completion: str = '') -> TokenUsage:
        in_tok = max(1, len(prompt) // 4) if prompt else 0
        out_tok = max(1, len(completion) // 4) if completion else 0
        return TokenUsage(input_tokens=in_tok, output_tokens=out_tok, total_tokens=in_tok + out_tok)
