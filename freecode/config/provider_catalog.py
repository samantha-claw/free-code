"""Provider catalog — every supported free/provider API backend."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

TransportType = Literal["openai_chat", "anthropic_messages"]

# Default base URLs
NVIDIA_NIM_BASE = "https://integrate.api.nvidia.com/v1"
OPENROUTER_BASE = "https://openrouter.ai/api/v1"
GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta/openai"
GROQ_BASE = "https://api.groq.com/openai/v1"
OPENCODE_ZEN_BASE = "https://opencode.ai/zen/v1"
DEEPSEEK_BASE = "https://api.deepseek.com/anthropic"
OLLAMA_BASE = "http://localhost:11434"


@dataclass(frozen=True, slots=True)
class ProviderDescriptor:
    """Static metadata for a provider backend."""

    provider_id: str
    transport_type: TransportType
    credential_env: str | None = None
    credential_url: str | None = None
    default_base_url: str | None = None
    free_tier: bool = True
    capabilities: tuple[str, ...] = ()


PROVIDER_CATALOG: dict[str, ProviderDescriptor] = {
    "nvidia_nim": ProviderDescriptor(
        provider_id="nvidia_nim",
        transport_type="openai_chat",
        credential_env="NVIDIA_NIM_API_KEY",
        credential_url="https://build.nvidia.com/settings/api-keys",
        default_base_url=NVIDIA_NIM_BASE,
        free_tier=True,
        capabilities=("chat", "streaming", "tools", "thinking"),
    ),
    "groq": ProviderDescriptor(
        provider_id="groq",
        transport_type="openai_chat",
        credential_env="GROQ_API_KEY",
        credential_url="https://console.groq.com/keys",
        default_base_url=GROQ_BASE,
        free_tier=True,
        capabilities=("chat", "streaming", "tools"),
    ),
    "openrouter": ProviderDescriptor(
        provider_id="openrouter",
        transport_type="anthropic_messages",
        credential_env="OPENROUTER_API_KEY",
        credential_url="https://openrouter.ai/keys",
        default_base_url=OPENROUTER_BASE,
        free_tier=True,
        capabilities=("chat", "streaming", "tools", "thinking", "native_anthropic"),
    ),
    "google_gemini": ProviderDescriptor(
        provider_id="google_gemini",
        transport_type="openai_chat",
        credential_env="GEMINI_API_KEY",
        credential_url="https://aistudio.google.com/apikey",
        default_base_url=GEMINI_BASE,
        free_tier=True,
        capabilities=("chat", "streaming", "tools"),
    ),
    "opencode_zen": ProviderDescriptor(
        provider_id="opencode_zen",
        transport_type="openai_chat",
        credential_env="OPENCODE_ZEN_API_KEY",
        credential_url="https://opencode.ai",
        default_base_url=OPENCODE_ZEN_BASE,
        free_tier=True,
        capabilities=("chat", "streaming"),
    ),
    "deepseek": ProviderDescriptor(
        provider_id="deepseek",
        transport_type="anthropic_messages",
        credential_env="DEEPSEEK_API_KEY",
        credential_url="https://platform.deepseek.com/api_keys",
        default_base_url=DEEPSEEK_BASE,
        free_tier=False,
        capabilities=("chat", "streaming", "tools", "thinking", "native_anthropic"),
    ),
    "ollama": ProviderDescriptor(
        provider_id="ollama",
        transport_type="anthropic_messages",
        default_base_url=OLLAMA_BASE,
        free_tier=True,
        capabilities=("chat", "streaming", "tools", "native_anthropic", "local"),
    ),
}

SUPPORTED_PROVIDER_IDS: tuple[str, ...] = tuple(PROVIDER_CATALOG.keys())

# Default priority order for failover (first = primary)
DEFAULT_PROVIDER_PRIORITY: tuple[str, ...] = (
    "nvidia_nim",
    "groq",
    "openrouter",
    "google_gemini",
    "deepseek",
)