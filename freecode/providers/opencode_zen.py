"""OpenCode Zen provider — OpenAI-compatible endpoint."""

from __future__ import annotations

import json
import time

import httpx
from loguru import logger
from openai import AsyncOpenAI

from .base import BaseProvider, ModelInfo, ProviderConfig


class OpencodeZenProvider(BaseProvider):
    """OpenCode Zen — free AI API via opencode.ai."""

    def __init__(self, config: ProviderConfig):
        super().__init__(config)
        base_url = config.base_url or "https://opencode.ai/zen/v1"
        self._client = AsyncOpenAI(
            api_key=config.api_key,
            base_url=base_url,
            timeout=httpx.Timeout(
                connect=config.http_connect_timeout,
                read=config.http_read_timeout,
                write=config.http_write_timeout,
                pool=10.0,
            ),
        )

    def _build_payload(
        self, model: str, messages: list[dict], *,
        system: str | None = None, max_tokens: int = 4096,
        temperature: float = 0.7, tools: list[dict] | None = None,
        **_kwargs,
    ) -> dict:
        msgs = []
        if system:
            msgs.append({"role": "system", "content": system})
        msgs.extend(messages)

        payload: dict = {
            "model": model,
            "messages": msgs,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "stream": False,
        }
        if tools:
            payload["tools"] = self._convert_tools(tools)
        return payload

    @staticmethod
    def _convert_tools(tools: list[dict]) -> list[dict]:
        converted = []
        for tool in tools:
            converted.append({
                "type": "function",
                "function": {
                    "name": tool.get("name", ""),
                    "description": tool.get("description", ""),
                    "parameters": tool.get("input_schema", {}),
                },
            })
        return converted

    def _convert_response(self, response: dict, model: str) -> dict:
        choice = response.get("choices", [{}])[0]
        message = choice.get("message", {})
        content = message.get("content", "")
        anthropic_content = []
        if isinstance(content, str) and content:
            anthropic_content.append({"type": "text", "text": content})
        return {
            "id": f"msg_{int(time.time() * 1000)}",
            "type": "message",
            "role": "assistant",
            "model": model,
            "content": anthropic_content or [{"type": "text", "text": ""}],
            "stop_reason": "end_turn",
            "stop_sequence": None,
            "usage": {
                "input_tokens": response.get("usage", {}).get("prompt_tokens", 0),
                "output_tokens": response.get("usage", {}).get("completion_tokens", 0),
            },
        }

    async def chat(self, model: str, messages: list[dict], **kwargs) -> dict:
        payload = self._build_payload(model, messages, **kwargs)
        response = await self._client.chat.completions.create(**payload)
        return self._convert_response(response.model_dump(), model)

    async def chat_stream(self, model: str, messages: list[dict], **kwargs):
        payload = self._build_payload(model, messages, **kwargs)
        payload["stream"] = True
        stream = await self._client.chat.completions.create(**payload)
        async for chunk in stream:
            data = chunk.model_dump()
            choice = data.get("choices", [{}])[0]
            delta = choice.get("delta", {})
            content = delta.get("content", "")
            if content:
                event = {
                    "type": "content_block_delta",
                    "index": 0,
                    "delta": {"type": "text_delta", "text": content},
                }
                yield f"event: content_block_delta\ndata: {json.dumps(event)}\n\n"
        yield f"event: message_stop\ndata: {json.dumps({'type': 'message_stop'})}\n\n"

    async def list_models(self) -> list[str]:
        try:
            models = await self._client.models.list()
            return [m.id for m in models]
        except Exception as exc:
            logger.warning("OpenCode Zen model list failed: {}", exc)
            return ["gpt-4o", "claude-sonnet-4-20250514"]

    async def cleanup(self) -> None:
        await self._client.close()