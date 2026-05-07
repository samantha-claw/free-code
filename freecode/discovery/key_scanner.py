"""API key auto-discovery — scan the system for existing free API keys."""

from __future__ import annotations

import os
import re
from pathlib import Path

# Environment variable names for each provider
KEY_ENV_MAP = {
    "nvidia_nim": ["NVIDIA_NIM_API_KEY", "NVIDIA_API_KEY", "NIM_API_KEY"],
    "openrouter": ["OPENROUTER_API_KEY", "OPEN_ROUTER_API_KEY"],
    "google_gemini": ["GEMINI_API_KEY", "GOOGLE_API_KEY", "GOOGLE_GENERATIVE_AI_API_KEY"],
    "groq": ["GROQ_API_KEY"],
    "opencode_zen": ["OPENCODE_ZEN_API_KEY", "OPENCODE_API_KEY"],
    "deepseek": ["DEEPSEEK_API_KEY"],
}

# Key prefix patterns for scan detection
KEY_PREFIX_MAP = {
    "nvidia_nim": "nvapi-",
    "openrouter": "sk-or-",
    "google_gemini": "AIza",
    "groq": "gsk_",
    "opencode_zen": "sk-",
    "deepseek": "sk-",
}

# Known config files to scan
SCAN_FILES = [
    Path.home() / ".bashrc",
    Path.home() / ".zshrc",
    Path.home() / ".profile",
    Path.home() / ".env",
    Path.home() / ".config" / "free-code" / ".env",
]

# Known tool config directories to check
SCAN_DIRS = [
    Path.home() / ".openclaw",
    Path.home() / ".hermes",
    Path.home() / ".opencode",
    Path.home() / ".config" / "claude-code",
]


def scan_environment() -> dict[str, str]:
    """Scan os.environ for known API key variables.

    Returns: {provider_id: api_key}
    """
    found: dict[str, str] = {}
    for provider_id, env_names in KEY_ENV_MAP.items():
        for env_name in env_names:
            value = os.environ.get(env_name, "").strip()
            if value and len(value) > 10:
                found[provider_id] = value
                break
    return found


def scan_file(path: Path) -> dict[str, str]:
    """Scan a single file for API key patterns.

    Returns: {provider_id: api_key}
    """
    found: dict[str, str] = {}
    if not path.is_file():
        return found

    try:
        content = path.read_text(errors="ignore")
    except OSError:
        return found

    # Look for KEY=VALUE patterns
    for provider_id, env_names in KEY_ENV_MAP.items():
        for env_name in env_names:
            pattern = rf'{env_name}\s*[=:]\s*["\']?([^\s"\'#]+)'
            match = re.search(pattern, content)
            if match:
                value = match.group(1).strip()
                if value and len(value) > 10 and not value.startswith("$"):
                    if provider_id not in found:
                        found[provider_id] = value

    return found


def scan_directory(dir_path: Path) -> dict[str, str]:
    """Scan known config files in a directory for API keys."""
    found: dict[str, str] = {}
    if not dir_path.is_dir():
        return found

    for item in dir_path.rglob("*.env"):
        found.update(scan_file(item))

    for item in dir_path.rglob("*.json"):
        if item.stat().st_size < 1_000_000:  # skip huge files
            found.update(scan_file(item))

    for item in dir_path.rglob("*.yaml"):
        if item.stat().st_size < 100_000:
            found.update(scan_file(item))

    return found


def scan_all() -> dict[str, tuple[str, str]]:
    """Full system scan for API keys.

    Returns: {provider_id: (api_key, source_description)}
    """
    found: dict[str, tuple[str, str]] = {}

    # 1. Environment variables (highest priority)
    env_results = scan_environment()
    for pid, key in env_results.items():
        found[pid] = (key, "environment variable")

    # 2. Known shell config files
    for path in SCAN_FILES:
        file_results = scan_file(path)
        for pid, key in file_results.items():
            if pid not in found:
                found[pid] = (key, str(path))

    # 3. Known tool config directories
    for dir_path in SCAN_DIRS:
        dir_results = scan_directory(dir_path)
        for pid, key in dir_results.items():
            if pid not in found:
                found[pid] = (key, str(dir_path))

    # 4. Current directory .env
    cwd_env = Path(".env")
    if cwd_env.exists():
        cwd_results = scan_file(cwd_env)
        for pid, key in cwd_results.items():
            if pid not in found:
                found[pid] = (key, ".env in current directory")

    return found