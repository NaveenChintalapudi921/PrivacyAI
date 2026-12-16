import time
from dataclasses import dataclass
from typing import Any

from .exceptions import PolicyViolationError, ProviderError, ProviderUnavailableError
from .registry import ProviderRegistry
from .schemas import LLMRequest, LLMResponse


@dataclass
class ProviderRouteConfig:
    id: str
    name: str
    provider_type: str
    base_url: str
    model: str
    api_key: str
    timeout: int = 60
    max_tokens: int = 1024
    retry_count: int = 1
    is_active: bool = True
    is_default: bool = False
    is_local: bool = False
    fallback_provider_id: str | None = None
    allowed_classifications: tuple[str, ...] = ('PUBLIC', 'INTERNAL', 'CONFIDENTIAL', 'RESTRICTED')
    extra_headers: dict[str, str] | None = None


class LLMRouter:
    """Centralized policy-aware LLM router with controlled fallback."""

    def __init__(self, configs: list[ProviderRouteConfig]):
        self.configs = {str(c.id): c for c in configs if c.is_active}

    def select_config(
        self,
        *,
        explicit_provider_id: str | None = None,
        agent_provider_id: str | None = None,
        agent_allowed_providers: list[str] | None = None,
        classification: str = 'INTERNAL',
    ) -> ProviderRouteConfig:
        candidates: list[ProviderRouteConfig] = []
        if explicit_provider_id and str(explicit_provider_id) in self.configs:
            candidates.append(self.configs[str(explicit_provider_id)])
        elif agent_provider_id and str(agent_provider_id) in self.configs:
            candidates.append(self.configs[str(agent_provider_id)])
        else:
            defaults = [c for c in self.configs.values() if c.is_default]
            candidates.extend(defaults or list(self.configs.values()))

        if not candidates:
            raise ProviderUnavailableError('No active LLM provider is configured for this organization.')

        selected = candidates[0]
        if agent_allowed_providers and selected.provider_type not in agent_allowed_providers:
            raise PolicyViolationError(f'Agent is not permitted to use provider {selected.provider_type}.')
        if classification == 'RESTRICTED' and not selected.is_local and 'RESTRICTED' not in selected.allowed_classifications:
            raise PolicyViolationError('Restricted data cannot be routed to this external provider.')
        return selected

    def invoke(
        self,
        request: LLMRequest,
        *,
        explicit_provider_id: str | None = None,
        agent_provider_id: str | None = None,
        agent_allowed_providers: list[str] | None = None,
        classification: str = 'INTERNAL',
        privacy_verified: bool = False,
    ) -> LLMResponse:
        config = self.select_config(
            explicit_provider_id=explicit_provider_id,
            agent_provider_id=agent_provider_id,
            agent_allowed_providers=agent_allowed_providers,
            classification=classification,
        )
        if not config.is_local and not privacy_verified:
            raise PolicyViolationError('External LLM requests must pass through Privacy Gateway verification.')

        try:
            return self._execute_with_retry(config, request)
        except ProviderError:
            if config.fallback_provider_id and str(config.fallback_provider_id) in self.configs:
                fallback = self.configs[str(config.fallback_provider_id)]
                if agent_allowed_providers and fallback.provider_type not in agent_allowed_providers:
                    raise
                if classification == 'RESTRICTED' and not fallback.is_local and 'RESTRICTED' not in fallback.allowed_classifications:
                    raise
                if not fallback.is_local and not privacy_verified:
                    raise
                return self._execute_with_retry(fallback, request)
            raise

    def _execute_with_retry(self, config: ProviderRouteConfig, request: LLMRequest) -> LLMResponse:
        adapter = ProviderRegistry.create(
            config.provider_type,
            base_url=config.base_url,
            model=request.model or config.model,
            api_key=config.api_key,
            timeout=config.timeout,
            max_tokens=config.max_tokens,
            extra_headers=config.extra_headers,
        )
        attempts = max(1, config.retry_count + 1)
        last_exc: Exception | None = None
        for attempt in range(attempts):
            try:
                return adapter.generate(request)
            except ProviderError as exc:
                last_exc = exc
                if exc.code in ('PROVIDER_AUTH_FAILED', 'PROVIDER_VALIDATION_ERROR', 'MODEL_NOT_FOUND', 'POLICY_VIOLATION'):
                    raise
                if attempt < attempts - 1:
                    time.sleep(min(0.5 * (attempt + 1), 2.0))
        assert last_exc is not None
        raise last_exc
