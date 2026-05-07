"""Ollama provider — local models via Anthropic-native Messages API."""

from __future__ import annotations

import json
import time

import httpx
from loguru import logger

from .base import BaseProvider, ModelInfo, ProviderConfig


class OllamaProvider(BaseProvider):
    """Ollama — local models via Anthropic-compatible API (ollama 0.6+)."""

    def __init__(self, config: ProviderConfig):
        super().__init__(config)
        self._base = config.base_url or "http://localhost:11434"
        self._client: httpx.AsyncClient | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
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
        payload = self._build_payload(model, messages, **kwargs)
        resp = await client.post(f"{self._base}/v1/messages", json=payload)
        resp.raise_for_status()
        return resp.json()

    async def chat_stream(self, model: str, messages: list[dict], **kwargs):
        client = await self._get_client()
        payload = self._build_payload(model, messages, **kwargs)
        payload["stream"] = True
        async with client.stream(
            "POST", f"{self._base}/v1/messages", json=payload
        ) as resp:
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                if line.startswith("data: "):
                    yield f"{line}\n\n"

    def _build_payload(
        self, model: str, messages: list[dict], *,
        system: str | None = None, max_tokens: int = 4096,
        temperature: float = 0.7, tools: list[dict] | None = None,
        **_kwargs,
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
        return payload

    async def list_models(self) -> list[str]:
        try:
            client = await self._get_client()
            resp = await client.get(f"{self._base}/api/tags")
            resp.raise_for_status()
            data = resp.json()
            return [m.get("name", "") for m in data.get("models", []) if m.get("name")]
        except Exception as exc:
            logger.warning("Ollama model list failed: {} (is it running?)", exc)
            return []

    async def health_check(self) -> bool:
        try:
            await self.list_models()
            return True
        except Exception:
            return False

    async def cleanup(self) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None