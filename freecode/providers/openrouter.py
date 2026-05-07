"""OpenRouter provider — Anthropic-native Messages API."""

from __future__ import annotations

import json
import time

import httpx
from loguru import logger

from .base import BaseProvider, ModelInfo, ProviderConfig


class OpenRouterProvider(BaseProvider):
    """OpenRouter — native Anthropic Messages API transport with free models."""

    FREE_MODELS = [
        "google/gemini-2.5-flash:free",
        "google/gemini-2.5-pro:free",
        "meta-llama/llama-4-maverick:free",
        "deepseek/deepseek-r1:free",
        "qwen/qwen3.6-plus-preview:free",
        "nvidia/nemotron-3-super-120b-a12b:free",
        "stepfun/step-3.5-flash:free",
    ]

    def __init__(self, config: ProviderConfig):
        super().__init__(config)
        self._base = config.base_url or "https://openrouter.ai/api/v1"
        self._headers: dict[str, str] = {
            "Content-Type": "application/json",
            "HTTP-Referer": "https://github.com/free-code",
            "X-Title": "Free Code",
        }
        if config.api_key:
            self._headers["Authorization"] = f"Bearer {config.api_key}"
        self._client: httpx.AsyncClient | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                headers=self._headers,
                timeout=httpx.Timeout(
                    connect=self.config.http_connect_timeout,
                    read=self.config.http_read_timeout,
                    write=self.config.http_write_timeout,
                    pool=10.0,
                ),
            )
        return self._client

    async def chat(self, model: str, messages: list[dict], **kwargs) -> dict:
        client = await self._get_client()
        payload = self._build_anthropic_payload(model, messages, **kwargs)
        resp = await client.post(f"{self._base}/messages", json=payload)
        resp.raise_for_status()
        return resp.json()

    async def chat_stream(self, model: str, messages: list[dict], **kwargs):
        client = await self._get_client()
        payload = self._build_anthropic_payload(model, messages, **kwargs)
        payload["stream"] = True
        async with client.stream("POST", f"{self._base}/messages", json=payload) as resp:
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                if line.startswith("data: "):
                    yield f"{line}\n\n"

    def _build_anthropic_payload(
        self, model: str, messages: list[dict], *,
        system: str | None = None, max_tokens: int = 4096,
        temperature: float = 0.7, tools: list[dict] | None = None,
        thinking: bool = False, thinking_budget: int | None = None,
    ) -> dict:
        payload: dict = {
            "model": model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        if system:
            payload["system"] = system
        if tools:
            payload["tools"] = tools
        if thinking and self.config.enable_thinking:
            budget = thinking_budget or 4096
            payload["thinking"] = {"type": "enabled", "budget_tokens": budget}
        return payload

    async def list_models(self) -> list[str]:
        try:
            client = await self._get_client()
            resp = await client.get(f"{self._base}/models")
            resp.raise_for_status()
            data = resp.json()
            models = []
            for m in data.get("data", []):
                mid = m.get("id", "")
                # Include all models but mark free ones
                models.append(mid)
            return models if models else self.FREE_MODELS
        except Exception as exc:
            logger.warning("OpenRouter model list failed: {}", exc)
            return self.FREE_MODELS

    async def cleanup(self) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None