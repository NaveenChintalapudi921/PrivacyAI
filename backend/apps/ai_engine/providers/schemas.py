from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class ProviderType(str, Enum):
    OPENAI = 'openai'
    AZURE_OPENAI = 'azure_openai'
    GEMINI = 'gemini'
    CLAUDE = 'claude'
    OLLAMA = 'ollama'
    CUSTOM = 'custom'


class Capability(str, Enum):
    TEXT_GENERATION = 'text_generation'
    STREAMING = 'streaming'
    STRUCTURED_OUTPUT = 'structured_output'
    MULTIMODAL = 'multimodal'


@dataclass
class TokenUsage:
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    estimated_cost_usd: float | None = None


@dataclass
class LLMRequest:
    prompt: str
    model: str | None = None
    system_prompt: str | None = None
    max_tokens: int = 1024
    temperature: float = 0.2
    stream: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class LLMResponse:
    text: str
    provider: str
    model: str
    usage: TokenUsage = field(default_factory=TokenUsage)
    latency_ms: int = 0
    finish_reason: str = 'stop'
    raw_metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class ProviderHealth:
    available: bool
    provider: str
    model: str | None = None
    latency_ms: int = 0
    error: str | None = None
    details: dict[str, Any] = field(default_factory=dict)


@dataclass
class ModelInfo:
    id: str
    name: str
    provider: str
    capabilities: list[str] = field(default_factory=list)
    context_window: int | None = None
