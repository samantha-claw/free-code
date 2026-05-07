"""Model auto-discovery — query each working provider for available models."""

from __future__ import annotations

from loguru import logger

from freecode.config.provider_catalog import PROVIDER_CATALOG
from freecode.config.settings import Settings
from freecode.providers.base import ProviderConfig
from freecode.providers.registry import ProviderRegistry


async def discover_models(
    settings: Settings,
    *,
    provider_ids: list[str] | None = None,
) -> dict[str, list[str]]:
    """Discover available models from all working providers.

    Args:
        settings: Application settings.
        provider_ids: Optional subset of providers to query. Defaults to all enabled.

    Returns:
        {provider_id: [model_id]} for providers that responded successfully.
    """
    registry = ProviderRegistry(settings)
    ids = provider_ids or settings.enabled_providers()

    if not ids:
        logger.warning("No enabled providers found for model discovery")
        return {}

    result: dict[str, list[str]] = {}
    for pid in ids:
        try:
            provider = registry.get_provider(pid)
            models = await provider.list_models()
            if models:
                result[pid] = models
                logger.info("Found {} models from {}", len(models), pid)
            else:
                logger.warning("No models returned from {}", pid)
        except Exception as exc:
            logger.warning("Model discovery failed for {}: {}", pid, exc)

    await registry.cleanup()
    return result


async def validate_key(provider_id: str, api_key: str, base_url: str = "") -> bool:
    """Quick validation: does this API key work? Calls list_models as a lightweight check."""
    import httpx

    descriptor = PROVIDER_CATALOG.get(provider_id)
    if not descriptor:
        return False

    url = base_url or descriptor.default_base_url or ""
    if not url:
        return False

    try:
        if descriptor.transport_type == "openai_chat":
            # Use OpenAI-compatible /models endpoint
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(
                    f"{url}/models",
                    headers={"Authorization": f"Bearer {api_key}"},
                )
                return resp.status_code == 200
        else:
            # Anthropic-native providers
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(
                    f"{url}/models",
                    headers={
                        "x-api-key": api_key,
                        "anthropic-version": "2023-06-01",
                    },
                )
                return resp.status_code == 200
    except Exception:
        return False