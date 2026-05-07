"""NVIDIA NIM provider — OpenAI-compatible chat completions."""

from __future__ import annotations

import json
import time

import httpx
from loguru import logger
from openai import AsyncOpenAI

from freecode.providers.base import BaseProvider, ModelInfo, ProviderConfig


class NvidiaNimProvider(BaseProvider):
    """NVIDIA NIM APIs via OpenAI-compatible endpoint."""

    def __init__(self, config: ProviderConfig):
        super().__init__(config)
        self._client = AsyncOpenAI(
            api_key=config.api_key,
            base_url=config.base_url,
            timeout=httpx.Timeout(
                connect=config.http_connect_timeout,
                read=config.http_read_timeout,
                write=config.http_write_timeout,
                pool=10.0,
            ),
        )

    def _build_payload(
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

        if thinking and self.config.enable_thinking:
            budget = thinking_budget or 4096
            payload["extra_body"] = {
                "thinking": {"type": "enabled", "budget_tokens": budget}
            }

        return payload

    @staticmethod
    def _convert_tools(tools: list[dict]) -> list[dict]:
        """Convert Anthropic-format tools to OpenAI-format."""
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
        """Convert OpenAI chat response to Anthropic messages format."""
        choice = response.get("choices", [{}])[0]
        message = choice.get("message", {})
        content = message.get("content", "")

        anthropic_content = []
        if isinstance(content, str) and content:
            anthropic_content.append({"type": "text", "text": content})

        # Handle tool calls
        tool_calls = message.get("tool_calls", [])
        for tc in tool_calls:
            func = tc.get("function", {})
            try:
                args = json.loads(func.get("arguments", "{}"))
            except json.JSONDecodeError:
                args = {}
            anthropic_content.append({
                "type": "tool_use",
                "id": tc.get("id", ""),
                "name": func.get("name", ""),
                "input": args,
            })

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
        payload = self._build_payload(
            model, messages, system=system, max_tokens=max_tokens,
            temperature=temperature, tools=tools, thinking=thinking,
            thinking_budget=thinking_budget,
        )
        response = await self._client.chat.completions.create(**payload)
        return self._convert_response(response.model_dump(), model)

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
        payload = self._build_payload(
            model, messages, system=system, max_tokens=max_tokens,
            temperature=temperature, tools=tools, thinking=thinking,
            thinking_budget=thinking_budget,
        )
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
                    "delta": {
                        "type": "text_delta",
                        "text": content,
                    },
                }
                yield f"event: content_block_delta\ndata: {json.dumps(event)}\n\n"

        # Send end event
        yield f"event: message_stop\ndata: {json.dumps({'type': 'message_stop'})}\n\n"

    async def list_models(self) -> list[str]:
        try:
            models = await self._client.models.list()
            return [m.id for m in models]
        except Exception as exc:
            logger.warning("NVIDIA NIM model list failed: {}", exc)
            return [
                "moonshotai/kimi-k2.6",
                "deepseek-ai/deepseek-v4-pro",
                "z-ai/glm-5.1",
                "meta/llama-4-maverick-17b-128e-instruct",
                "qwen/qwen3-235b-a22b",
            ]

    async def cleanup(self) -> None:
        await self._client.close()