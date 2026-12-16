import json
import time
from collections.abc import Iterator
import requests

from .base import BaseLLMProvider
from .exceptions import (
    ModelNotFoundError,
    ProviderAuthError,
    ProviderRateLimitError,
    ProviderTimeoutError,
    ProviderUnavailableError,
    ProviderValidationError,
)
from .schemas import Capability, LLMRequest, LLMResponse, ModelInfo, ProviderHealth, ProviderType, TokenUsage


class AzureOpenAIProvider(BaseLLMProvider):
    provider_type = ProviderType.AZURE_OPENAI.value
    DEFAULT_API_VERSION = '2024-10-21'

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.deployment = self.extra_headers.get('x-azure-deployment') or self.model
        self.api_version = self.extra_headers.get('x-azure-api-version') or self.DEFAULT_API_VERSION

    def validate_configuration(self) -> None:
        if not self.base_url or not self.base_url.startswith(('http://', 'https://')):
            raise ProviderValidationError('Azure OpenAI requires a valid resource endpoint URL.')
        if not self.deployment:
            raise ProviderValidationError('Azure OpenAI deployment name is required.')
        if not self.api_key:
            raise ProviderValidationError('Azure OpenAI API key is required.')

    def _headers(self) -> dict[str, str]:
        return {
            'api-key': self.api_key,
            'Content-Type': 'application/json',
        }

    def _handle_http_error(self, response: requests.Response) -> None:
        if response.status_code in (401, 403):
            raise ProviderAuthError('Azure OpenAI authentication failed.')
        if response.status_code == 404:
            raise ModelNotFoundError('Requested Azure OpenAI deployment was not found.')
        if response.status_code == 429:
            raise ProviderRateLimitError('Azure OpenAI rate limit exceeded.')
        if response.status_code >= 500:
            raise ProviderUnavailableError('Azure OpenAI service is unavailable.')
        if response.status_code >= 400:
            raise ProviderValidationError(f'Azure OpenAI rejected request ({response.status_code}).')

    def generate(self, request: LLMRequest) -> LLMResponse:
        self.validate_configuration()
        deployment = request.model or self.deployment
        messages = []
        if request.system_prompt:
            messages.append({'role': 'system', 'content': request.system_prompt})
        messages.append({'role': 'user', 'content': request.prompt})
        payload = {
            'messages': messages,
            'max_completion_tokens': min(request.max_tokens, self.max_tokens),
            'stream': False,
        }
        url = f'{self.base_url}/openai/deployments/{deployment}/chat/completions'
        started = time.monotonic()
        try:
            with requests.Session() as session:
                session.trust_env = False
                resp = session.post(
                    url,
                    params={'api-version': self.api_version},
                    headers=self._headers(),
                    json=payload,
                    timeout=self.timeout,
                )
        except requests.Timeout as exc:
            raise ProviderTimeoutError('Azure OpenAI request timed out.') from exc
        except requests.RequestException as exc:
            raise ProviderUnavailableError('Azure OpenAI endpoint is unreachable.') from exc
        self._handle_http_error(resp)
        data = resp.json()
        choice = (data.get('choices') or [{}])[0]
        text = str((choice.get('message') or {}).get('content') or '')
        usage_raw = data.get('usage') or {}
        usage = TokenUsage(
            input_tokens=int(usage_raw.get('prompt_tokens') or 0),
            output_tokens=int(usage_raw.get('completion_tokens') or 0),
            total_tokens=int(usage_raw.get('total_tokens') or 0),
        )
        return LLMResponse(
            text=text,
            provider=self.provider_type,
            model=data.get('model') or deployment,
            usage=usage,
            latency_ms=int((time.monotonic() - started) * 1000),
            finish_reason=str(choice.get('finish_reason') or 'stop'),
        )

    def generate_stream(self, request: LLMRequest) -> Iterator[str]:
        self.validate_configuration()
        deployment = request.model or self.deployment
        messages = []
        if request.system_prompt:
            messages.append({'role': 'system', 'content': request.system_prompt})
        messages.append({'role': 'user', 'content': request.prompt})
        payload = {
            'messages': messages,
            'max_completion_tokens': min(request.max_tokens, self.max_tokens),
            'stream': True,
        }
        url = f'{self.base_url}/openai/deployments/{deployment}/chat/completions'
        try:
            with requests.Session() as session:
                session.trust_env = False
                with session.post(
                    url,
                    params={'api-version': self.api_version},
                    headers=self._headers(),
                    json=payload,
                    timeout=self.timeout,
                    stream=True,
                ) as resp:
                    self._handle_http_error(resp)
                    for line in resp.iter_lines(decode_unicode=True):
                        if not line or not line.startswith('data:'):
                            continue
                        chunk_str = line[5:].strip()
                        if chunk_str == '[DONE]':
                            break
                        chunk = json.loads(chunk_str)
                        delta = ((chunk.get('choices') or [{}])[0].get('delta') or {}).get('content')
                        if delta:
                            yield str(delta)
        except requests.Timeout as exc:
            raise ProviderTimeoutError('Azure OpenAI stream timed out.') from exc
        except requests.RequestException as exc:
            raise ProviderUnavailableError('Azure OpenAI endpoint is unreachable.') from exc

    def list_models(self) -> list[ModelInfo]:
        self.validate_configuration()
        return [
            ModelInfo(
                id=self.deployment,
                name=self.deployment,
                provider=self.provider_type,
                capabilities=[Capability.TEXT_GENERATION.value, Capability.STREAMING.value],
            )
        ]

    def health_check(self) -> ProviderHealth:
        started = time.monotonic()
        try:
            self.validate_configuration()
            with requests.Session() as session:
                session.trust_env = False
                resp = session.get(
                    f'{self.base_url}/openai/models',
                    params={'api-version': self.api_version},
                    headers=self._headers(),
                    timeout=min(10, self.timeout),
                )
            self._handle_http_error(resp)
            return ProviderHealth(
                available=True,
                provider=self.provider_type,
                model=self.deployment,
                latency_ms=int((time.monotonic() - started) * 1000),
            )
        except Exception as exc:
            return ProviderHealth(
                available=False,
                provider=self.provider_type,
                model=self.deployment,
                latency_ms=int((time.monotonic() - started) * 1000),
                error=getattr(exc, 'code', 'PROVIDER_UNAVAILABLE'),
            )
