"""Base provider interface and configuration."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class ProviderConfig:
    """Configuration for a provider instance."""

    api_key: str
    base_url: str = ""
    rate_limit: int = 40
    rate_window: int = 60
    max_concurrency: int = 5
    http_read_timeout: float = 120.0
    http_write_timeout: float = 10.0
    http_connect_timeout: float = 5.0
    enable_thinking: bool = True
    proxy: str = ""


@dataclass
class ModelInfo:
    """Metadata about an available model."""

    model_id: str
    supports_thinking: bool | None = None
    provider_id: str = ""


class BaseProvider(ABC):
    """Abstract provider back-end.

    Each provider translates the Anthropic Messages API into its own
    native format (OpenAI chat completions or native Anthropic messages).
    """

    def __init__(self, config: ProviderConfig):
        self.config = config

    @abstractmethod
    async def chat(
        self,
        model: str,
        messages: list[dict],
        *,
        system: str | None = None,
        max_tokens: int = 4096,
        temperature: float = 0.7,
        tools: list[dict] | None = None,
        thinking: bool = False,
        thinking_budget: int | None = None,
    ) -> dict:
        """Send a chat request. Returns an Anthropic-formatted response dict."""
        ...

    @abstractmethod
    async def chat_stream(
        self,
        model: str,
        messages: list[dict],
        *,
        system: str | None = None,
        max_tokens: int = 4096,
        temperature: float = 0.7,
        tools: list[dict] | None = None,
        thinking: bool = False,
        thinking_budget: int | None = None,
    ):
        """Stream a chat request. Yields Anthropic-formatted SSE strings."""
        ...

    @abstractmethod
    async def list_models(self) -> list[str]:
        """Return available model IDs from this provider."""
        ...

    async def list_model_infos(self) -> frozenset[ModelInfo]:
        """Return available models with metadata."""
        model_ids = await self.list_models()
        return frozenset(ModelInfo(model_id=mid) for mid in model_ids)

    async def health_check(self) -> bool:
        """Quick check if the provider is reachable and authenticated."""
        try:
            await self.list_models()
            return True
        except Exception:
            return False

    async def cleanup(self) -> None:
        """Release any provider resources."""
        pass

    def supports_thinking(self) -> bool:
        return self.config.enable_thinking