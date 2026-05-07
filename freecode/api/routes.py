"""FastAPI route handlers — Anthropic-compatible endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from loguru import logger

from freecode.api.services import ClaudeProxyService
from freecode.config.settings import Settings, get_settings

router = APIRouter()

SUPPORTED_CLAUDE_MODELS = [
    {"id": "claude-opus-4-20250514", "display_name": "Claude Opus 4", "created_at": "2025-05-14T00:00:00Z"},
    {"id": "claude-sonnet-4-20250514", "display_name": "Claude Sonnet 4", "created_at": "2025-05-14T00:00:00Z"},
    {"id": "claude-haiku-4-20250514", "display_name": "Claude Haiku 4", "created_at": "2025-05-14T00:00:00Z"},
    {"id": "claude-3-opus-20240229", "display_name": "Claude 3 Opus", "created_at": "2024-02-29T00:00:00Z"},
    {"id": "claude-3-5-sonnet-20241022", "display_name": "Claude 3.5 Sonnet", "created_at": "2024-10-22T00:00:00Z"},
    {"id": "claude-3-haiku-20240307", "display_name": "Claude 3 Haiku", "created_at": "2024-03-07T00:00:00Z"},
    {"id": "claude-3-5-haiku-20241022", "display_name": "Claude 3.5 Haiku", "created_at": "2024-10-22T00:00:00Z"},
]


async def require_auth(request: Request) -> None:
    """Validate the Anthropic auth header."""
    settings: Settings = request.app.state.settings
    token = settings.anthropic_auth_token
    if not token:
        return

    auth_header = request.headers.get("x-api-key", "")
    if not auth_header:
        auth_header = request.headers.get("authorization", "").removeprefix("Bearer ").strip()

    if auth_header != token:
        raise HTTPException(status_code=401, detail="Invalid API key")


def get_registry(request: Request):
    return request.app.state.registry


def get_service(
    request: Request,
) -> ClaudeProxyService:
    settings: Settings = request.app.state.settings
    registry = request.app.state.registry
    return ClaudeProxyService(settings, registry)


# ---- Routes ----

@router.post("/v1/messages")
async def create_message(
    request: Request,
    _auth=Depends(require_auth),
):
    """Create a message (always streaming)."""
    body = await request.json()
    service = get_service(request)
    return await service.create_message(body)


@router.api_route("/v1/messages", methods=["HEAD", "OPTIONS"])
async def probe_messages():
    return Response(status_code=204, headers={"Allow": "POST, HEAD, OPTIONS"})


@router.post("/v1/messages/count_tokens")
async def count_tokens(
    request: Request,
    _auth=Depends(require_auth),
):
    """Count tokens."""
    body = await request.json()
    service = get_service(request)
    return await service.count_tokens(body)


@router.api_route("/v1/messages/count_tokens", methods=["HEAD", "OPTIONS"])
async def probe_count_tokens():
    return Response(status_code=204, headers={"Allow": "POST, HEAD, OPTIONS"})


@router.get("/v1/models")
async def list_models(
    request: Request,
    _auth=Depends(require_auth),
):
    """List models — includes Claude models + discovered provider models."""
    registry = request.app.state.registry
    settings: Settings = request.app.state.settings

    models = list(SUPPORTED_CLAUDE_MODELS)

    # Add discovered provider models
    for info in registry.cached_model_infos():
        models.append({
            "id": f"anthropic/{info.model_id}",
            "display_name": info.model_id,
            "created_at": "1970-01-01T00:00:00Z",
        })

    # Add tier-mapped models
    for tier in ("opus", "sonnet", "haiku"):
        resolved = settings.resolve_model(f"claude-{tier}-4-20250514")
        models.append({
            "id": f"free-code-{tier}",
            "display_name": f"Free-Code {tier.title()} → {resolved}",
            "created_at": "1970-01-01T00:00:00Z",
        })

    return {
        "data": models,
        "has_more": False,
        "first_id": models[0]["id"] if models else None,
        "last_id": models[-1]["id"] if models else None,
    }


@router.get("/")
async def root(request: Request):
    """Status with active providers."""
    registry = request.app.state.registry
    settings: Settings = request.app.state.settings
    cached = registry.cached_models()
    return {
        "status": "ok",
        "active_providers": list(cached.keys()),
        "model_count": sum(len(v) for v in cached.values()),
        "failover_enabled": settings.failover_enabled,
        "tiers": {
            "opus": settings.model_opus or settings.model,
            "sonnet": settings.model_sonnet or settings.model,
            "haiku": settings.model_haiku or settings.model,
        },
    }


@router.get("/health")
async def health(request: Request):
    """Health check with provider statuses."""
    registry = request.app.state.registry
    health_status = await registry.health_check_all()
    overall = all(health_status.values()) if health_status else False
    return {
        "status": "healthy" if overall else "degraded",
        "providers": health_status,
    }