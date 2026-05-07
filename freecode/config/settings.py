"""Centralized configuration via environment variables and .env files."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from .provider_catalog import DEFAULT_PROVIDER_PRIORITY, SUPPORTED_PROVIDER_IDS


def _env_files() -> list[Path]:
    """Env files in priority order (last wins)."""
    files = [Path(".env")]
    config_env = Path.home() / ".config" / "free-code" / ".env"
    if config_env.exists():
        files.insert(0, config_env)
    if explicit := os.environ.get("FREE_CODE_ENV"):
        files.append(Path(explicit))
    return files


class Settings(BaseSettings):
    """Free-Code application settings."""

    # ---- Provider API keys ----
    nvidia_nim_api_key: str = Field(default="", validation_alias="NVIDIA_NIM_API_KEY")
    openrouter_api_key: str = Field(default="", validation_alias="OPENROUTER_API_KEY")
    gemini_api_key: str = Field(default="", validation_alias="GEMINI_API_KEY")
    groq_api_key: str = Field(default="", validation_alias="GROQ_API_KEY")
    opencode_zen_api_key: str = Field(default="", validation_alias="OPENCODE_ZEN_API_KEY")
    deepseek_api_key: str = Field(default="", validation_alias="DEEPSEEK_API_KEY")

    # ---- Model routing ----
    model: str = Field(
        default="nvidia_nim/moonshotai/kimi-k2.6",
        description="Default model for all Claude requests (fallback). Format: provider/model",
    )
    model_opus: str | None = Field(default=None, validation_alias="MODEL_OPUS")
    model_sonnet: str | None = Field(default=None, validation_alias="MODEL_SONNET")
    model_haiku: str | None = Field(default=None, validation_alias="MODEL_HAIKU")

    # ---- Thinking ----
    enable_model_thinking: bool = Field(default=True, validation_alias="ENABLE_MODEL_THINKING")
    enable_opus_thinking: bool | None = Field(default=None, validation_alias="ENABLE_OPUS_THINKING")
    enable_sonnet_thinking: bool | None = Field(default=None, validation_alias="ENABLE_SONNET_THINKING")
    enable_haiku_thinking: bool | None = Field(default=None, validation_alias="ENABLE_HAIKU_THINKING")

    # ---- Failover ----
    failover_enabled: bool = Field(default=True, validation_alias="FAILOVER_ENABLED")
    provider_priority: list[str] = Field(
        default_factory=list,
        validation_alias="PROVIDER_PRIORITY",
    )

    # ---- Server ----
    host: str = "0.0.0.0"
    port: int = 8082
    anthropic_auth_token: str = Field(default="freecc", validation_alias="ANTHROPIC_AUTH_TOKEN")

    # ---- Rate limiting ----
    provider_rate_limit: int = Field(default=40, validation_alias="PROVIDER_RATE_LIMIT")
    provider_rate_window: int = Field(default=60, validation_alias="PROVIDER_RATE_WINDOW")
    provider_max_concurrency: int = Field(default=5, validation_alias="PROVIDER_MAX_CONCURRENCY")

    # ---- HTTP ----
    http_read_timeout: float = 120.0
    http_write_timeout: float = 10.0
    http_connect_timeout: float = 5.0

    # ---- Ollama (local) ----
    ollama_base_url: str = Field(default="http://localhost:11434", validation_alias="OLLAMA_BASE_URL")

    model_config = SettingsConfigDict(
        env_file=_env_files(),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @model_validator(mode="after")
    def _normalize_priority(self) -> Settings:
        if not self.provider_priority:
            self.provider_priority = list(DEFAULT_PROVIDER_PRIORITY)
        # Filter to known providers only
        self.provider_priority = [
            p for p in self.provider_priority if p in SUPPORTED_PROVIDER_IDS
        ]
        return self

    def resolve_model(self, claude_model_name: str) -> str:
        """Map a Claude model name (opus/sonnet/haiku) to the configured provider model."""
        name_lower = claude_model_name.lower()
        if "opus" in name_lower and self.model_opus:
            return self.model_opus
        if "haiku" in name_lower and self.model_haiku:
            return self.model_haiku
        if "sonnet" in name_lower and self.model_sonnet:
            return self.model_sonnet
        return self.model

    def resolve_thinking(self, claude_model_name: str) -> bool:
        """Whether thinking is enabled for the given Claude model."""
        name_lower = claude_model_name.lower()
        if "opus" in name_lower and self.enable_opus_thinking is not None:
            return self.enable_opus_thinking
        if "haiku" in name_lower and self.enable_haiku_thinking is not None:
            return self.enable_haiku_thinking
        if "sonnet" in name_lower and self.enable_sonnet_thinking is not None:
            return self.enable_sonnet_thinking
        return self.enable_model_thinking

    def provider_has_credential(self, provider_id: str) -> bool:
        """Check if we have a credential for the given provider."""
        key_map = {
            "nvidia_nim": self.nvidia_nim_api_key,
            "openrouter": self.openrouter_api_key,
            "google_gemini": self.gemini_api_key,
            "groq": self.groq_api_key,
            "opencode_zen": self.opencode_zen_api_key,
            "deepseek": self.deepseek_api_key,
            "ollama": "ollama",  # local, no key needed
        }
        return bool(key_map.get(provider_id, "").strip())

    def enabled_providers(self) -> list[str]:
        """Return provider IDs that have credentials configured."""
        return [pid for pid in self.provider_priority if self.provider_has_credential(pid)]


@lru_cache
def get_settings() -> Settings:
    return Settings()