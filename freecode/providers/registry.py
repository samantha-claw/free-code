"""Provider registry with automatic failover."""

from __future__ import annotations

import asyncio
from contextlib import suppress
from typing import Any

from loguru import logger

from freecode.config.provider_catalog import PROVIDER_CATALOG, ProviderDescriptor
from freecode.config.settings import Settings
from freecode.core.failover import FailoverRouter, ProviderHealth
from freecode.providers.base import BaseProvider, ModelInfo, ProviderConfig


def _create_provider(provider_id: str, descriptor: ProviderDescriptor, settings: Settings) -> BaseProvider:
    """Factory: instantiate the right provider class for the given provider_id."""
    config = ProviderConfig(
        api_key=_get_key(provider_id, descriptor, settings),
        base_url=descriptor.default_base_url or "",
        rate_limit=settings.provider_rate_limit,
        rate_window=settings.provider_rate_window,
        max_concurrency=settings.provider_max_concurrency,
        http_read_timeout=settings.http_read_timeout,
        http_write_timeout=settings.http_write_timeout,
        http_connect_timeout=settings.http_connect_timeout,
        enable_thinking=settings.enable_model_thinking,
    )

    if provider_id == "nvidia_nim":
        from freecode.providers.nvidia_nim import NvidiaNimProvider
        return NvidiaNimProvider(config)
    elif provider_id == "groq":
        from freecode.providers.groq import GroqProvider
        return GroqProvider(config)
    elif provider_id == "openrouter":
        from freecode.providers.openrouter import OpenRouterProvider
        return OpenRouterProvider(config)
    elif provider_id == "google_gemini":
        from freecode.providers.google_gemini import GeminiProvider
        return GeminiProvider(config)
    elif provider_id == "opencode_zen":
        from freecode.providers.opencode_zen import OpencodeZenProvider
        return OpencodeZenProvider(config)
    elif provider_id == "deepseek":
        from freecode.providers.deepseek import DeepSeekProvider
        return DeepSeekProvider(config)
    elif provider_id == "ollama":
        from freecode.providers.ollama import OllamaProvider
        return OllamaProvider(config)
    else:
        raise ValueError(f"Unknown provider: {provider_id}")


def _get_key(provider_id: str, descriptor: ProviderDescriptor, settings: Settings) -> str:
    """Extract the API key for a provider from settings."""
    key_map: dict[str, str] = {
        "nvidia_nim": settings.nvidia_nim_api_key,
        "openrouter": settings.openrouter_api_key,
        "google_gemini": settings.gemini_api_key,
        "groq": settings.groq_api_key,
        "opencode_zen": settings.opencode_zen_api_key,
        "deepseek": settings.deepseek_api_key,
        "ollama": "ollama",
    }
    return key_map.get(provider_id, "")


class ProviderRegistry:
    """Manages provider instances, model discovery, and failover routing."""

    def __init__(self, settings: Settings):
        self._settings = settings
        self._providers: dict[str, BaseProvider] = {}
        self._model_ids: dict[str, frozenset[str]] = {}
        self._model_infos: dict[str, dict[str, ModelInfo]] = {}
        self._router = FailoverRouter()

    def _enabled_provider_ids(self) -> list[str]:
        """Return provider IDs that are enabled and priority-ordered."""
        return [
            pid
            for pid in (self._settings.enabled_providers() or self._settings.provider_priority)
            if pid in PROVIDER_CATALOG
        ]

    def get_provider(self, provider_id: str) -> BaseProvider:
        """Get or create a provider instance."""
        if provider_id not in self._providers:
            descriptor = PROVIDER_CATALOG[provider_id]
            self._providers[provider_id] = _create_provider(
                provider_id, descriptor, self._settings
            )
        return self._providers[provider_id]

    async def discover_models(self) -> dict[str, list[str]]:
        """Discover models from all enabled providers. Returns {provider_id: [model_ids]}."""
        result: dict[str, list[str]] = {}
        provider_ids = self._enabled_provider_ids()

        tasks: dict[str, asyncio.Task[list[str]]] = {}
        for pid in provider_ids:
            try:
                provider = self.get_provider(pid)
            except Exception as exc:
                logger.warning("Skipping provider {}: {}", pid, exc)
                continue
            tasks[pid] = asyncio.create_task(provider.list_models())

        gathered = await asyncio.gather(*tasks.values(), return_exceptions=True)
        for (pid, _), models in zip(tasks.items(), gathered, strict=True):
            if isinstance(models, BaseException):
                logger.warning("Model discovery failed for {}: {}", pid, models)
                continue
            result[pid] = models
            self._model_ids[pid] = frozenset(models)
            self._model_infos[pid] = {
                mid: ModelInfo(model_id=mid, provider_id=pid) for mid in models
            }
            logger.info("Discovered {} models from {}", len(models), pid)

        return result

    async def health_check_all(self) -> dict[str, bool]:
        """Run health checks on all enabled providers."""
        results: dict[str, bool] = {}
        for pid in self._enabled_provider_ids():
            try:
                provider = self.get_provider(pid)
                healthy = await provider.health_check()
                self._router.record(pid, healthy)
                results[pid] = healthy
            except Exception as exc:
                logger.warning("Health check error for {}: {}", pid, exc)
                self._router.record(pid, False)
                results[pid] = False
        return results

    def get_best_provider(self, model_ref: str) -> tuple[str, str]:
        """Return (provider_id, model_id) for the given model ref, with failover.

        The model_ref is in 'provider/model' format. If the primary provider is
        unhealthy, fall back through the priority list.
        """
        if "/" in model_ref:
            primary_provider = model_ref.split("/", 1)[0]
            model_id = model_ref.split("/", 1)[1]
        else:
            primary_provider = self._enabled_provider_ids()[0] if self._enabled_provider_ids() else "nvidia_nim"
            model_id = model_ref

        # Try primary
        if self._settings.failover_enabled and not self._router.is_healthy(primary_provider):
            logger.info("Primary provider {} is unhealthy, searching for fallback", primary_provider)
            # Find first healthy fallback
            for fallback_pid in self._enabled_provider_ids():
                if fallback_pid == primary_provider:
                    continue
                if self._router.is_healthy(fallback_pid):
                    # Use same or equivalent model
                    fallback_models = self._model_ids.get(fallback_pid, frozenset())
                    fallback_model = next(iter(fallback_models), model_id)
                    logger.info("Falling back to {}:{}", fallback_pid, fallback_model)
                    return fallback_pid, fallback_model
        else:
            self._router.record(primary_provider, True)

        return primary_provider, model_id

    def cached_models(self) -> dict[str, list[str]]:
        """Return all cached model IDs by provider."""
        return {pid: list(ids) for pid, ids in self._model_ids.items() if ids}

    def cached_model_infos(self) -> list[ModelInfo]:
        """Return all cached model infos."""
        infos: list[ModelInfo] = []
        for pid in self._enabled_provider_ids():
            models = self._model_ids.get(pid, frozenset())
            for mid in sorted(models):
                infos.append(ModelInfo(model_id=f"{pid}/{mid}", provider_id=pid))
        return infos

    async def cleanup(self) -> None:
        """Close all providers."""
        for pid, provider in list(self._providers.items()):
            with suppress(Exception):
                await provider.cleanup()
        self._providers.clear()
        self._model_ids.clear()
        self._model_infos.clear()