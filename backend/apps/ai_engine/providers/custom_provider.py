from .exceptions import ProviderValidationError
from .openai_provider import OpenAIProvider
from .schemas import ProviderType


class CustomOpenAICompatibleProvider(OpenAIProvider):
    provider_type = ProviderType.CUSTOM.value

    def __init__(self, **kwargs):
        super().__init__(**kwargs)

    def validate_configuration(self) -> None:
        if not self.base_url or not self.base_url.startswith(('http://', 'https://')):
            raise ProviderValidationError('Custom provider requires a valid http(s) base_url.')
        if not self.model:
            raise ProviderValidationError('Model identifier is required.')
        if not self.api_key:
            raise ProviderValidationError('Custom provider API key is required.')
