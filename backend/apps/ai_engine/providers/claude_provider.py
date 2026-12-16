import time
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


class ClaudeProvider(BaseLLMProvider):
    provider_type = ProviderType.CLAUDE.value
    DEFAULT_BASE_URL = 'https://api.anthropic.com/v1'
    ANTHROPIC_VERSION = '2023-06-01'

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        if not self.base_url:
            self.base_url = self.DEFAULT_BASE_URL
        if not self.model:
            self.model = 'claude-3-5-sonnet-latest'

    def validate_configuration(self) -> None:
        super().validate_configuration()
        if not self.api_key:
            raise ProviderValidationError('Anthropic API key is required.')

    def _headers(self) -> dict[str, str]:
        return {
            'x-api-key': self.api_key,
            'anthropic-version': self.ANTHROPIC_VERSION,
            'Content-Type': 'application/json',
            **self.extra_headers,
        }

    def _handle_http_error(self, response: requests.Response) -> None:
        if response.status_code in (401, 403):
            raise ProviderAuthError('Anthropic authentication failed.')
        if response.status_code == 404:
            raise ModelNotFoundError('Requested Claude model was not found.')
        if response.status_code == 429:
            raise ProviderRateLimitError('Anthropic rate limit exceeded.')
        if response.status_code >= 500:
            raise ProviderUnavailableError('Anthropic service is unavailable.')
        if response.status_code >= 400:
            raise ProviderValidationError(f'Anthropic rejected request ({response.status_code}).')

    def generate(self, request: LLMRequest) -> LLMResponse:
        self.validate_configuration()
        model = request.model or self.model
        payload: dict = {
            'model': model,
            'max_tokens': min(request.max_tokens, self.max_tokens),
            'temperature': request.temperature,
            'messages': [{'role': 'user', 'content': request.prompt}],
        }
        if request.system_prompt:
            payload['system'] = request.system_prompt
        started = time.monotonic()
        try:
            with requests.Session() as session:
                session.trust_env = False
                resp = session.post(
                    f'{self.base_url}/messages',
                    headers=self._headers(),
                    json=payload,
                    timeout=self.timeout,
                )
        except requests.Timeout as exc:
            raise ProviderTimeoutError('Anthropic request timed out.') from exc
        except requests.RequestException as exc:
            raise ProviderUnavailableError('Anthropic endpoint is unreachable.') from exc
        self._handle_http_error(resp)
        data = resp.json()
        blocks = data.get('content') or []
        text = ''.join(str(b.get('text') or '') for b in blocks if b.get('type') == 'text')
        usage_raw = data.get('usage') or {}
        in_tok = int(usage_raw.get('input_tokens') or 0)
        out_tok = int(usage_raw.get('output_tokens') or 0)
        return LLMResponse(
            text=text,
            provider=self.provider_type,
            model=data.get('model') or model,
            usage=TokenUsage(input_tokens=in_tok, output_tokens=out_tok, total_tokens=in_tok + out_tok),
            latency_ms=int((time.monotonic() - started) * 1000),
            finish_reason=str(data.get('stop_reason') or 'end_turn'),
        )

    def list_models(self) -> list[ModelInfo]:
        self.validate_configuration()
        try:
            with requests.Session() as session:
                session.trust_env = False
                resp = session.get(f'{self.base_url}/models', headers=self._headers(), timeout=min(10, self.timeout))
        except requests.Timeout as exc:
            raise ProviderTimeoutError('Anthropic model list timed out.') from exc
        except requests.RequestException as exc:
            raise ProviderUnavailableError('Anthropic endpoint is unreachable.') from exc
        self._handle_http_error(resp)
        items = resp.json().get('data') or []
        return [
            ModelInfo(
                id=str(item.get('id')),
                name=str(item.get('display_name') or item.get('id')),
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
