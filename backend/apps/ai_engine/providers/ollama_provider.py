import json
import os
import time
from collections.abc import Iterator
import requests

from .base import BaseLLMProvider
from .exceptions import (
    ModelNotFoundError,
    ProviderTimeoutError,
    ProviderUnavailableError,
    ProviderValidationError,
)
from .schemas import Capability, LLMRequest, LLMResponse, ModelInfo, ProviderHealth, ProviderType, TokenUsage


class OllamaProvider(BaseLLMProvider):
    provider_type = ProviderType.OLLAMA.value

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        if not self.base_url:
            self.base_url = os.getenv('OLLAMA_BASE_URL', 'http://127.0.0.1:11434').rstrip('/')
        if not self.model:
            self.model = os.getenv('OLLAMA_MODEL', 'llama3.2:3b')

    def generate(self, request: LLMRequest) -> LLMResponse:
        self.validate_configuration()
        model = request.model or self.model
        payload = {
            'model': model,
            'prompt': request.prompt,
            'stream': False,
            'options': {
                'num_predict': min(request.max_tokens, self.max_tokens),
                'temperature': request.temperature,
            },
        }
        if request.system_prompt:
            payload['system'] = request.system_prompt
        started = time.monotonic()
        try:
            with requests.Session() as session:
                session.trust_env = False
                resp = session.post(f'{self.base_url}/api/generate', json=payload, timeout=self.timeout)
        except requests.Timeout as exc:
            raise ProviderTimeoutError('Ollama request timed out.') from exc
        except requests.RequestException as exc:
            raise ProviderUnavailableError('Ollama endpoint is unreachable.') from exc
        if resp.status_code == 404:
            raise ModelNotFoundError('Requested Ollama model is not loaded.')
        if resp.status_code >= 500:
            raise ProviderUnavailableError('Ollama service error.')
        if resp.status_code >= 400:
            raise ProviderValidationError(f'Ollama rejected request ({resp.status_code}).')
        data = resp.json()
        in_tok = int(data.get('prompt_eval_count') or 0)
        out_tok = int(data.get('eval_count') or 0)
        return LLMResponse(
            text=str(data.get('response') or ''),
            provider=self.provider_type,
            model=data.get('model') or model,
            usage=TokenUsage(input_tokens=in_tok, output_tokens=out_tok, total_tokens=in_tok + out_tok),
            latency_ms=int((time.monotonic() - started) * 1000),
            finish_reason='stop' if data.get('done') else 'length',
        )

    def generate_stream(self, request: LLMRequest) -> Iterator[str]:
        self.validate_configuration()
        model = request.model or self.model
        payload = {
            'model': model,
            'prompt': request.prompt,
            'stream': True,
            'options': {'num_predict': min(request.max_tokens, self.max_tokens), 'temperature': request.temperature},
        }
        if request.system_prompt:
            payload['system'] = request.system_prompt
        try:
            with requests.Session() as session:
                session.trust_env = False
                with session.post(f'{self.base_url}/api/generate', json=payload, timeout=self.timeout, stream=True) as resp:
                    if resp.status_code == 404:
                        raise ModelNotFoundError('Requested Ollama model is not loaded.')
                    if resp.status_code >= 400:
                        raise ProviderUnavailableError('Ollama stream failed.')
                    for line in resp.iter_lines(decode_unicode=True):
                        if not line:
                            continue
                        chunk = json.loads(line)
                        if chunk.get('response'):
                            yield str(chunk['response'])
        except requests.Timeout as exc:
            raise ProviderTimeoutError('Ollama stream timed out.') from exc
        except requests.RequestException as exc:
            raise ProviderUnavailableError('Ollama endpoint is unreachable.') from exc

    def list_models(self) -> list[ModelInfo]:
        try:
            with requests.Session() as session:
                session.trust_env = False
                resp = session.get(f'{self.base_url}/api/tags', timeout=min(5, self.timeout))
        except requests.Timeout as exc:
            raise ProviderTimeoutError('Ollama model list timed out.') from exc
        except requests.RequestException as exc:
            raise ProviderUnavailableError('Ollama endpoint is unreachable.') from exc
        if resp.status_code >= 400:
            raise ProviderUnavailableError('Ollama returned an error.')
        models = resp.json().get('models') or []
        return [
            ModelInfo(
                id=str(item.get('name')),
                name=str(item.get('name')),
                provider=self.provider_type,
                capabilities=[Capability.TEXT_GENERATION.value, Capability.STREAMING.value],
            )
            for item in models
            if item.get('name')
        ]

    def health_check(self) -> ProviderHealth:
        started = time.monotonic()
        try:
            models = self.list_models()
            latency = int((time.monotonic() - started) * 1000)
            target = self.model if ':' in self.model else f'{self.model}:latest'
            available = any(m.id == target or m.id == self.model for m in models)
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
