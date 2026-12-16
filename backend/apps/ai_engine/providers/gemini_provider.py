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


class GeminiProvider(BaseLLMProvider):
    provider_type = ProviderType.GEMINI.value
    DEFAULT_BASE_URL = 'https://generativelanguage.googleapis.com/v1beta'

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        if not self.base_url:
            self.base_url = self.DEFAULT_BASE_URL
        if not self.model:
            self.model = 'gemini-2.5-flash'

    def validate_configuration(self) -> None:
        super().validate_configuration()
        if not self.api_key:
            raise ProviderValidationError('Gemini API key is required.')

    def _handle_http_error(self, response: requests.Response) -> None:
        if response.status_code in (401, 403):
            raise ProviderAuthError('Gemini authentication failed.')
        if response.status_code == 404:
            raise ModelNotFoundError('Requested Gemini model was not found.')
        if response.status_code == 429:
            raise ProviderRateLimitError('Gemini rate limit exceeded.')
        if response.status_code >= 500:
            raise ProviderUnavailableError('Gemini service is unavailable.')
        if response.status_code >= 400:
            raise ProviderValidationError(f'Gemini rejected request ({response.status_code}).')

    def generate(self, request: LLMRequest) -> LLMResponse:
        self.validate_configuration()
        model = request.model or self.model
        contents = [{'role': 'user', 'parts': [{'text': request.prompt}]}]
        payload: dict = {
            'contents': contents,
            'generationConfig': {
                'maxOutputTokens': min(request.max_tokens, self.max_tokens),
                'temperature': request.temperature,
            },
        }
        if request.system_prompt:
            payload['systemInstruction'] = {'parts': [{'text': request.system_prompt}]}
        started = time.monotonic()
        try:
            with requests.Session() as session:
                session.trust_env = False
                resp = session.post(
                    f'{self.base_url}/models/{model}:generateContent',
                    params={'key': self.api_key},
                    headers={'Content-Type': 'application/json', **self.extra_headers},
                    json=payload,
                    timeout=self.timeout,
                )
        except requests.Timeout as exc:
            raise ProviderTimeoutError('Gemini request timed out.') from exc
        except requests.RequestException as exc:
            raise ProviderUnavailableError('Gemini endpoint is unreachable.') from exc
        self._handle_http_error(resp)
        data = resp.json()
        candidates = data.get('candidates') or [{}]
        parts = ((candidates[0].get('content') or {}).get('parts') or [])
        text = ''.join(str(p.get('text') or '') for p in parts)
        usage_raw = data.get('usageMetadata') or {}
        in_tok = int(usage_raw.get('promptTokenCount') or 0)
        out_tok = int(usage_raw.get('candidatesTokenCount') or 0)
        usage = TokenUsage(
            input_tokens=in_tok,
            output_tokens=out_tok,
            total_tokens=int(usage_raw.get('totalTokenCount') or (in_tok + out_tok)),
        )
        return LLMResponse(
            text=text,
            provider=self.provider_type,
            model=model,
            usage=usage,
            latency_ms=int((time.monotonic() - started) * 1000),
            finish_reason=str(candidates[0].get('finishReason') or 'STOP').lower(),
        )

    def list_models(self) -> list[ModelInfo]:
        self.validate_configuration()
        try:
            with requests.Session() as session:
                session.trust_env = False
                resp = session.get(
                    f'{self.base_url}/models',
                    params={'key': self.api_key},
                    timeout=min(10, self.timeout),
                )
        except requests.Timeout as exc:
            raise ProviderTimeoutError('Gemini model list timed out.') from exc
        except requests.RequestException as exc:
            raise ProviderUnavailableError('Gemini endpoint is unreachable.') from exc
        self._handle_http_error(resp)
        items = resp.json().get('models') or []
        return [
            ModelInfo(
                id=str(item.get('name', '')).replace('models/', ''),
                name=str(item.get('displayName') or item.get('name', '')),
                provider=self.provider_type,
                capabilities=[Capability.TEXT_GENERATION.value, Capability.MULTIMODAL.value],
            )
            for item in items
            if item.get('name')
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
