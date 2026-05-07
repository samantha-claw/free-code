"""Free-Code server entry point."""

from __future__ import annotations

import sys


def main():
    """Start the Free-Code proxy server."""
    import uvicorn

    from freecode.config.settings import get_settings

    settings = get_settings()

    print(f" Free-Code v1.0.0")
    print(f" Starting on {settings.host}:{settings.port}")
    print(f" Providers: {settings.enabled_providers() or settings.provider_priority}")
    print(f" Failover: {'ON' if settings.failover_enabled else 'OFF'}")
    print()

    uvicorn.run(
        "freecode.api.app:create_app",
        factory=True,
        host=settings.host,
        port=settings.port,
        log_level="info",
        timeout_graceful_shutdown=5,
    )


if __name__ == "__main__":
    main()