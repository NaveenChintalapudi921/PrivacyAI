import time
from collections.abc import Iterator
import json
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


class OpenAIProvider(BaseLLMProvider):
    provider_type = ProviderType.OPENAI.value
    DEFAULT_BASE_URL = 'https://api.openai.com/v1'

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        if not self.base_url:
            self.base_url = self.DEFAULT_BASE_URL
        if not self.model:
            self.model = 'gpt-4o-mini'

    def validate_configuration(self) -> None:
        super().validate_configuration()
        if not self.api_key:
            raise ProviderValidationError('OpenAI API key is required.')

    def _headers(self) -> dict[str, str]:
        return {
            'Authorization': f'Bearer {self.api_key}',
            'Content-Type': 'application/json',
            **self.extra_headers,
        }

    def _handle_http_error(self, response: requests.Response) -> None:
        if response.status_code in (401, 403):
            raise ProviderAuthError('OpenAI authentication failed.')
        if response.status_code == 404:
            raise ModelNotFoundError('Requested OpenAI model was not found.')
        if response.status_code == 429:
            raise ProviderRateLimitError('OpenAI rate limit exceeded.')
        if response.status_code >= 500:
            raise ProviderUnavailableError('OpenAI service is unavailable.')
        if response.status_code >= 400:
            raise ProviderValidationError(f'OpenAI rejected request ({response.status_code}).')

    def generate(self, request: LLMRequest) -> LLMResponse:
        self.validate_configuration()
        model = request.model or self.model
        messages = []
        if request.system_prompt:
            messages.append({'role': 'system', 'content': request.system_prompt})
        messages.append({'role': 'user', 'content': request.prompt})
        payload = {
            'model': model,
            'messages': messages,
            'max_tokens': min(request.max_tokens, self.max_tokens),
            'temperature': request.temperature,
            'stream': False,
        }
        started = time.monotonic()
        try:
            with requests.Session() as session:
                session.trust_env = False
                resp = session.post(
                    f'{self.base_url}/chat/completions',
                    headers=self._headers(),
                    json=payload,
                    timeout=self.timeout,
                )
        except requests.Timeout as exc:
            raise ProviderTimeoutError('OpenAI request timed out.') from exc
        except requests.RequestException as exc:
            raise ProviderUnavailableError('OpenAI endpoint is unreachable.') from exc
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
            model=data.get('model') or model,
            usage=usage,
            latency_ms=int((time.monotonic() - started) * 1000),
            finish_reason=str(choice.get('finish_reason') or 'stop'),
        )

    def generate_stream(self, request: LLMRequest) -> Iterator[str]:
        self.validate_configuration()
        model = request.model or self.model
        messages = []
        if request.system_prompt:
            messages.append({'role': 'system', 'content': request.system_prompt})
        messages.append({'role': 'user', 'content': request.prompt})
        payload = {
            'model': model,
            'messages': messages,
            'max_tokens': min(request.max_tokens, self.max_tokens),
            'temperature': request.temperature,
            'stream': True,
        }
        try:
            with requests.Session() as session:
                session.trust_env = False
                with session.post(
                    f'{self.base_url}/chat/completions',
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
            raise ProviderTimeoutError('OpenAI stream timed out.') from exc
        except requests.RequestException as exc:
            raise ProviderUnavailableError('OpenAI endpoint is unreachable.') from exc

    def list_models(self) -> list[ModelInfo]:
        self.validate_configuration()
        try:
            with requests.Session() as session:
                session.trust_env = False
                resp = session.get(f'{self.base_url}/models', headers=self._headers(), timeout=min(10, self.timeout))
        except requests.Timeout as exc:
            raise ProviderTimeoutError('OpenAI model list timed out.') from exc
        except requests.RequestException as exc:
            raise ProviderUnavailableError('OpenAI endpoint is unreachable.') from exc
        self._handle_http_error(resp)
        items = resp.json().get('data') or []
        return [
            ModelInfo(
                id=str(item.get('id')),
                name=str(item.get('id')),
                provider=self.provider_type,
                capabilities=[Capability.TEXT_GENERATION.value, Capability.STREAMING.value],
            )
            for item in items
            if item.get('id')
        ]

    def health_check(self) -> ProviderHealth:
        started = time.monotonic()
        try:
            models = self.list_models()
            latency = int((time.monotonic() - started) * 1000)
            available = any(m.id == self.model for m in models) if models else True
            return ProviderHealth(
                available=available,
                provider=self.provider_type,
                model=self.model,
                latency_ms=latency,
                error=None if available else 'MODEL_NOT_FOUND',
            )
        except Exception as exc:
            return ProviderHealth(
                available=False,
                provider=self.provider_type,
                model=self.model,
                latency_ms=int((time.monotonic() - started) * 1000),
                error=getattr(exc, 'code', 'PROVIDER_UNAVAILABLE'),
            )
