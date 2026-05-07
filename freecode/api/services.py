"""Request service — orchestrates provider routing for Claude API calls."""

from __future__ import annotations

import json
import time
from typing import Any

from loguru import logger

from freecode.config.settings import Settings
from freecode.providers.registry import ProviderRegistry


class ClaudeProxyService:
    """Handles Anthropic API requests by routing to the appropriate provider."""

    def __init__(self, settings: Settings, registry: ProviderRegistry):
        self._settings = settings
        self._registry = registry

    async def create_message(self, request_data: dict[str, Any]) -> Any:
        """Process a POST /v1/messages request. Returns a StreamingResponse."""
        from fastapi.responses import StreamingResponse

        model_name = request_data.get("model", "")
        resolved = self._settings.resolve_model(model_name)
        provider_id, model_id = self._registry.get_best_provider(resolved)

        messages = request_data.get("messages", [])
        system = _extract_system(messages)
        max_tokens = request_data.get("max_tokens", 4096)
        temperature = request_data.get("temperature", 0.7)
        tools = request_data.get("tools")
        thinking = self._settings.resolve_thinking(model_name)

        stream = request_data.get("stream", True)

        if stream:
            return StreamingResponse(
                self._stream_response(
                    provider_id, model_id, messages, system=system,
                    max_tokens=max_tokens, temperature=temperature,
                    tools=tools, thinking=thinking,
                ),
                media_type="text/event-stream",
                headers={
                    "Cache-Control": "no-cache",
                    "Connection": "keep-alive",
                    "X-Accel-Buffering": "no",
                },
            )
        else:
            provider = self._registry.get_provider(provider_id)
            try:
                result = await provider.chat(
                    model_id, messages, system=system,
                    max_tokens=max_tokens, temperature=temperature,
                    tools=tools, thinking=thinking,
                )
                return result
            except Exception as exc:
                logger.error("Provider {} error: {}", provider_id, exc)
                return {
                    "type": "error",
                    "error": {
                        "type": "api_error",
                        "message": str(exc),
                    },
                }

    async def _stream_response(
        self, provider_id: str, model_id: str, messages: list[dict],
        **kwargs,
    ):
        """Stream from provider, with failover on first chunk failure."""
        from freecode.core.anthropic_protocol import (
            content_block_start_event,
            message_start_event,
            message_stop_event,
            ping_event,
        )

        full_model_ref = f"anthropic/{provider_id}/{model_id}"
        msg_id = f"msg_{int(time.time() * 1000)}"

        yield message_start_event(msg_id, full_model_ref)
        yield content_block_start_event(0)

        try:
            provider = self._registry.get_provider(provider_id)
            async for sse_chunk in provider.chat_stream(
                model_id, messages, **kwargs,
            ):
                yield sse_chunk
            self._registry._router.record(provider_id, True)
        except Exception as exc:
            logger.error("Streaming error from {}: {}", provider_id, exc)
            self._registry._router.record(provider_id, False)
            # Emit error as text delta so the client sees it
            from freecode.core.anthropic_protocol import text_delta_event
            yield text_delta_event(0, f"\n\n[Provider error: {exc}]")

        yield message_stop_event()

    async def count_tokens(self, request_data: dict[str, Any]) -> dict:
        """Handle POST /v1/messages/count_tokens."""
        from freecode.core.anthropic_protocol import count_tokens

        messages = request_data.get("messages", [])
        system = _extract_system(messages)
        model = request_data.get("model", "claude-sonnet-4-20250514")

        total = 0
        if system:
            total += count_tokens(system, model)
        for msg in messages:
            content = msg.get("content", "")
            if isinstance(content, str):
                total += count_tokens(content, model)
            elif isinstance(content, list):
                for block in content:
                    if isinstance(block, dict) and block.get("type") == "text":
                        total += count_tokens(block.get("text", ""), model)

        return {"input_tokens": total}


def _extract_system(messages: list[dict]) -> str | None:
    """Extract system prompt from messages list."""
    for msg in messages:
        if msg.get("role") == "system":
            content = msg.get("content", "")
            if isinstance(content, str):
                return content
            if isinstance(content, list) and content:
                return content[0].get("text", "") if isinstance(content[0], dict) else ""
    return None