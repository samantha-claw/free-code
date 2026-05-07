"""FastAPI application factory."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from loguru import logger

from freecode.config.settings import Settings, get_settings
from freecode.providers.registry import ProviderRegistry

from .routes import router


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup: discover models. Shutdown: cleanup providers."""
    settings: Settings = app.state.settings
    registry: ProviderRegistry = app.state.registry

    logger.info("Free-Code proxy starting on {}:{}", settings.host, settings.port)
    logger.info(
        "Enabled providers: {}",
        settings.enabled_providers() or settings.provider_priority,
    )

    # Discover models from all enabled providers
    try:
        models = await registry.discover_models()
        total = sum(len(v) for v in models.values())
        logger.info("Model discovery complete: {} models across {} providers", total, len(models))
    except Exception as exc:
        logger.warning("Model discovery had errors (continuing anyway): {}", exc)

    # Health check
    await registry.health_check_all()

    yield

    logger.info("Free-Code proxy shutting down")
    await registry.cleanup()


def create_app() -> FastAPI:
    """Build the FastAPI application."""
    settings = get_settings()

    app = FastAPI(
        title="Free-Code",
        version="1.0.0",
        description="One-command free Claude Code proxy",
        lifespan=lifespan,
    )

    app.state.settings = settings
    app.state.registry = ProviderRegistry(settings)

    app.include_router(router)

    @app.exception_handler(Exception)
    async def general_handler(request, exc: Exception):
        logger.error("Unhandled error: {}: {}", type(exc).__name__, exc)
        return JSONResponse(
            status_code=500,
            content={
                "type": "error",
                "error": {"type": "api_error", "message": str(exc)},
            },
        )

    return app