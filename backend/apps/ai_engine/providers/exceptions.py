class ProviderError(Exception):
    """Base exception for all LLM provider errors."""

    def __init__(self, message: str, code: str = 'PROVIDER_ERROR', status_code: int | None = None):
        super().__init__(message)
        self.code = code
        self.status_code = status_code


class ProviderAuthError(ProviderError):
    def __init__(self, message: str = 'Provider authentication failed.'):
        super().__init__(message, code='PROVIDER_AUTH_FAILED', status_code=401)


class ProviderUnavailableError(ProviderError):
    def __init__(self, message: str = 'Provider is unavailable.'):
        super().__init__(message, code='PROVIDER_UNAVAILABLE', status_code=503)


class ModelNotFoundError(ProviderError):
    def __init__(self, message: str = 'Requested model is not available.'):
        super().__init__(message, code='MODEL_NOT_FOUND', status_code=404)


class ProviderTimeoutError(ProviderError):
    def __init__(self, message: str = 'Provider request timed out.'):
        super().__init__(message, code='PROVIDER_TIMEOUT', status_code=504)


class ProviderRateLimitError(ProviderError):
    def __init__(self, message: str = 'Provider rate limit exceeded.'):
        super().__init__(message, code='PROVIDER_RATE_LIMITED', status_code=429)


class ProviderValidationError(ProviderError):
    def __init__(self, message: str = 'Invalid provider configuration or request.'):
        super().__init__(message, code='PROVIDER_VALIDATION_ERROR', status_code=400)


class PolicyViolationError(ProviderError):
    def __init__(self, message: str = 'Request blocked by organization security policy.'):
        super().__init__(message, code='POLICY_VIOLATION', status_code=403)
