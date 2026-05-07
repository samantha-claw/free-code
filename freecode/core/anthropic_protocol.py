"""Anthropic protocol compatibility — SSE streaming and token counting."""

from __future__ import annotations

import json
import time
from typing import Any


def format_sse_event(event_type: str, data: dict[str, Any]) -> str:
    """Format a dict as an SSE event string."""
    return f"event: {event_type}\ndata: {json.dumps(data)}\n\n"


def message_start_event(message_id: str, model: str) -> str:
    return format_sse_event("message_start", {
        "type": "message_start",
        "message": {
            "id": message_id,
            "type": "message",
            "role": "assistant",
            "model": model,
            "content": [],
        },
    })


def content_block_start_event(index: int, block_type: str = "text") -> str:
    return format_sse_event("content_block_start", {
        "type": "content_block_start",
        "index": index,
        "content_block": {"type": block_type, "text": ""},
    })


def text_delta_event(index: int, text: str) -> str:
    return format_sse_event("content_block_delta", {
        "type": "content_block_delta",
        "index": index,
        "delta": {"type": "text_delta", "text": text},
    })


def content_block_stop_event(index: int) -> str:
    return format_sse_event("content_block_stop", {
        "type": "content_block_stop",
        "index": index,
    })


def message_delta_event(stop_reason: str = "end_turn", usage: dict | None = None) -> str:
    payload: dict = {"type": "message_delta", "delta": {"stop_reason": stop_reason}}
    if usage:
        payload["usage"] = usage
    return format_sse_event("message_delta", payload)


def message_stop_event() -> str:
    return format_sse_event("message_stop", {"type": "message_stop"})


def ping_event() -> str:
    return format_sse_event("ping", {"type": "ping"})


def error_event(message: str, error_type: str = "api_error") -> str:
    return format_sse_event("error", {
        "type": "error",
        "error": {"type": error_type, "message": message},
    })


def build_stream_response(
    model: str,
    content: str,
    *,
    message_id: str | None = None,
) -> str:
    """Build a complete SSE stream for a simple text response."""
    msg_id = message_id or f"msg_{int(time.time() * 1000)}"
    events = [
        message_start_event(msg_id, model),
        content_block_start_event(0),
        text_delta_event(0, content),
        content_block_stop_event(0),
        message_delta_event(),
        message_stop_event(),
    ]
    return "".join(events)


def count_tokens(text: str, model: str = "claude-sonnet-4-20250514") -> int:
    """Estimate token count using tiktoken."""
    try:
        import tiktoken
        try:
            enc = tiktoken.encoding_for_model(model)
        except KeyError:
            enc = tiktoken.get_encoding("cl100k_base")
        return len(enc.encode(text))
    except Exception:
        return len(text) // 4