"""Failover routing — health tracking and provider rotation."""

from __future__ import annotations

import time
from dataclasses import dataclass, field


@dataclass
class ProviderHealth:
    """Track health state for a single provider."""

    failures: int = 0
    last_failure: float = 0.0
    last_success: float = 0.0
    cooldown_until: float = 0.0
    consecutive_failures: int = 0

    def is_healthy(self, now: float | None = None) -> bool:
        """Check if the provider is currently considered healthy."""
        now = now or time.time()
        if self.cooldown_until > now:
            return False
        return self.consecutive_failures < 3

    def record_success(self) -> None:
        now = time.time()
        self.last_success = now
        self.consecutive_failures = 0
        self.cooldown_until = 0.0

    def record_failure(self) -> None:
        now = time.time()
        self.failures += 1
        self.last_failure = now
        self.consecutive_failures += 1
        if self.consecutive_failures >= 3:
            # Exponential backoff: 30s, 60s, 120s, 240s (max 5 min)
            backoff = min(30 * (2 ** (self.consecutive_failures - 3)), 300)
            self.cooldown_until = now + backoff


class FailoverRouter:
    """Tracks health of providers and routes around unhealthy ones."""

    def __init__(self):
        self._health: dict[str, ProviderHealth] = {}

    def _get(self, provider_id: str) -> ProviderHealth:
        if provider_id not in self._health:
            self._health[provider_id] = ProviderHealth()
        return self._health[provider_id]

    def is_healthy(self, provider_id: str) -> bool:
        return self._get(provider_id).is_healthy()

    def record(self, provider_id: str, success: bool) -> None:
        health = self._get(provider_id)
        if success:
            health.record_success()
        else:
            health.record_failure()

    def get_health(self, provider_id: str) -> ProviderHealth:
        return self._get(provider_id)

    def all_healthy(self, provider_ids: list[str]) -> list[str]:
        """Return subset of provider_ids that are currently healthy."""
        return [pid for pid in provider_ids if self.is_healthy(pid)]

    def reset(self, provider_id: str) -> None:
        """Reset health tracking for a provider (e.g., after manual intervention)."""
        self._health.pop(provider_id, None)