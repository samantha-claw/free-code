"""Free-Code Setup Wizard — interactive CLI that auto-discovers and configures everything."""

from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path

from freecode.config.model_tiers import TierAssignment, assign_tiers
from freecode.config.provider_catalog import PROVIDER_CATALOG
from freecode.config.settings import Settings, get_settings
from freecode.discovery.key_scanner import scan_all
from freecode.discovery.model_discovery import discover_models, validate_key

BOLD = "\033[1m"
GREEN = "\033[32m"
YELLOW = "\033[33m"
RED = "\033[31m"
CYAN = "\033[36m"
DIM = "\033[2m"
RESET = "\033[0m"


def _print_header():
    print(f"\n{BOLD}{CYAN}╔══════════════════════════════════════╗")
    print(f"║      Free-Code Setup Wizard v1.0     ║")
    print(f"║  One command to free Claude Code     ║")
    print(f"╚══════════════════════════════════════╝{RESET}\n")


def _print_step(num: int, title: str):
    print(f"\n{BOLD}{CYAN}[Step {num}] {title}{RESET}")
    print(f"{DIM}{'─' * 50}{RESET}")


def _ask(prompt: str, default: str = "") -> str:
    suffix = f" [{default}]" if default else ""
    try:
        value = input(f"{prompt}{suffix}: ").strip()
    except (EOFError, KeyboardInterrupt):
        print()
        return default
    return value or default


def _ask_yes_no(prompt: str, default: bool = True) -> bool:
    hint = "Y/n" if default else "y/N"
    try:
        value = input(f"{prompt} [{hint}]: ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        print()
        return default
    if not value:
        return default
    return value in ("y", "yes")


def step1_scan_keys() -> dict[str, tuple[str, str]]:
    """Step 1: Scan system for existing API keys."""
    _print_step(1, "Scanning for API keys")

    print(f"  {DIM}Checking environment variables, shell configs,")
    print(f"  and known tool configs...{RESET}\n")

    found = scan_all()

    if not found:
        print(f"  {YELLOW}No API keys found automatically.{RESET}")
        print(f"  You'll need to add them manually.\n")
    else:
        for provider_id, (key, source) in found.items():
            descriptor = PROVIDER_CATALOG.get(provider_id)
            name = descriptor.provider_id if descriptor else provider_id
            masked = key[:8] + "..." + key[-4:] if len(key) > 12 else key
            free_tag = f"{GREEN}FREE{RESET}" if descriptor and descriptor.free_tier else f"{YELLOW}PAID{RESET}"
            print(f"  {GREEN}✓{RESET} {name:16} key={masked:20} from={source} {free_tag}")
        print()

    return found


async def step2_validate_keys(found: dict[str, tuple[str, str]]) -> dict[str, str]:
    """Step 2: Validate discovered keys."""
    _print_step(2, "Validating API keys")

    if not found:
        print(f"  {DIM}No keys to validate. Skipped.{RESET}\n")
        return {}

    print(f"  {DIM}Testing each key with a lightweight API call...{RESET}\n")

    valid: dict[str, str] = {}
    for provider_id, (key, source) in found.items():
        descriptor = PROVIDER_CATALOG.get(provider_id)
        base_url = descriptor.default_base_url if descriptor else ""

        print(f"  Testing {provider_id}...", end=" ", flush=True)
        is_valid = await validate_key(provider_id, key, base_url or "")

        if is_valid:
            print(f"{GREEN}VALID{RESET}")
            valid[provider_id] = key
        else:
            print(f"{RED}INVALID{RESET}")
            # Still include it — might be a transient failure
            valid[provider_id] = key

    print()
    return valid


async def step3_discover_models(valid_keys: dict[str, str]) -> dict[str, list[str]]:
    """Step 3: Discover available models from each valid provider."""
    _print_step(3, "Discovering available models")

    if not valid_keys:
        print(f"  {DIM}No valid keys. Using known model lists.{RESET}\n")
        # Return built-in defaults
        return {
            "nvidia_nim": ["moonshotai/kimi-k2.6", "deepseek-ai/deepseek-v4-pro", "z-ai/glm-5.1"],
        }

    # Write a temporary settings to use for discovery
    env_lines = []
    for pid, key in valid_keys.items():
        env_name = PROVIDER_CATALOG[pid].credential_env
        if env_name:
            env_lines.append(f"{env_name}={key}")

    # Write temp .env
    temp_env = Path(".env.setup")
    temp_env.write_text("\n".join(env_lines) + "\n")

    print(f"  {DIM}Querying each provider for available models...{RESET}\n")

    try:
        models = await discover_models(Settings())
    except Exception:
        models = {}
    finally:
        temp_env.unlink(missing_ok=True)

    for pid, model_list in models.items():
        print(f"  {provider_id_label(pid)}: {len(model_list)} models")
        for mid in model_list[:5]:
            print(f"    {DIM}• {mid}{RESET}")
        if len(model_list) > 5:
            print(f"    {DIM}... and {len(model_list) - 5} more{RESET}")

    if not models:
        print(f"  {YELLOW}No models discovered. Will use defaults.{RESET}")

    print()
    return models


def step4_assign_tiers(models: dict[str, list[str]]) -> TierAssignment:
    """Step 4: Auto-assign models to Opus/Sonnet/Haiku tiers."""
    _print_step(4, "Auto-assigning models to Claude tiers")

    assignment = assign_tiers(models)

    print(f"\n  {BOLD}Model Tier Assignments:{RESET}")
    for tier, label in [("opus", "Opus  (best reasoning)"), ("sonnet", "Sonnet (balanced)"), ("haiku", "Haiku  (fast/cheap)")]:
        value = getattr(assignment, tier)
        if value:
            print(f"  {GREEN}✓{RESET} {label}: {BOLD}{value}{RESET}")
        else:
            print(f"  {RED}✗{RESET} {label}: {YELLOW}not available{RESET}")

    print()

    # Let user override
    if _ask_yes_no("  Customize tier assignments?", default=False):
        for tier, label in [("opus", "Opus"), ("sonnet", "Sonnet"), ("haiku", "Haiku")]:
            current = getattr(assignment, tier) or ""
            new_value = _ask(f"  {label} model", default=current)
            if new_value and new_value != current:
                setattr(assignment, tier, new_value)

    return assignment


def step5_generate_config(
    assignment: TierAssignment,
    valid_keys: dict[str, str],
    models: dict[str, list[str]],
):
    """Step 5: Generate .env and Claude Code settings."""
    _print_step(5, "Generating configuration files")

    # Generate .env
    env_path = Path(".env")
    lines = [
        "# Free-Code Configuration",
        "# Auto-generated by setup wizard",
        "",
    ]

    # API Keys
    lines.append("# ─── API Keys ───")
    for pid, key in valid_keys.items():
        env_name = PROVIDER_CATALOG[pid].credential_env
        if env_name:
            lines.append(f"{env_name}={key}")
    lines.append("")

    # Model tiers
    lines.append("# ─── Model Tiers ───")
    if assignment.opus:
        lines.append(f"MODEL_OPUS={assignment.opus}")
    if assignment.sonnet:
        lines.append(f"MODEL_SONNET={assignment.sonnet}")
    if assignment.haiku:
        lines.append(f"MODEL_HAIKU={assignment.haiku}")
    # Default fallback
    lines.append(f"MODEL={assignment.haiku or assignment.sonnet or assignment.opus or 'nvidia_nim/moonshotai/kimi-k2.6'}")
    lines.append("")

    # Thinking
    lines.append("# ─── Thinking ───")
    lines.append("ENABLE_MODEL_THINKING=true")
    lines.append("")

    # Server
    lines.append("# ─── Server ───")
    lines.append("ANTHROPIC_AUTH_TOKEN=freecc")
    lines.append("PORT=8082")
    lines.append("")

    # Failover
    lines.append("# ─── Failover ───")
    lines.append("FAILOVER_ENABLED=true")
    provider_list = ",".join(valid_keys.keys()) if valid_keys else "nvidia_nim,groq,openrouter"
    lines.append(f"PROVIDER_PRIORITY={provider_list}")
    lines.append("")

    env_path.write_text("\n".join(lines))
    print(f"  {GREEN}✓{RESET} Written {env_path.absolute()}")

    # Generate Claude Code settings.json
    settings_dir = Path.home() / ".claude"
    settings_dir.mkdir(exist_ok=True)
    settings_path = settings_dir / "settings.json"

    existing = {}
    if settings_path.exists():
        try:
            existing = json.loads(settings_path.read_text())
        except json.JSONDecodeError:
            existing = {}

    # Merge env config
    env_config = existing.get("env", {})
    env_config.update({
        "ANTHROPIC_BASE_URL": "http://localhost:8082",
        "ANTHROPIC_AUTH_TOKEN": "freecc",
    })
    if assignment.haiku:
        env_config["ANTHROPIC_MODEL"] = f"anthropic/{assignment.haiku}"
    if assignment.opus:
        env_config["ANTHROPIC_DEFAULT_OPUS_MODEL"] = f"anthropic/{assignment.opus}"
    if assignment.sonnet:
        env_config["ANTHROPIC_DEFAULT_SONNET_MODEL"] = f"anthropic/{assignment.sonnet}"
    if assignment.haiku:
        env_config["ANTHROPIC_DEFAULT_HAIKU_MODEL"] = f"anthropic/{assignment.haiku}"

    existing["env"] = env_config

    # Ensure model is set
    if "model" not in existing:
        existing["model"] = "opus"

    settings_path.write_text(json.dumps(existing, indent=2) + "\n")
    print(f"  {GREEN}✓{RESET} Updated {settings_path}")

    # Generate launch alias
    bashrc = Path.home() / ".bashrc"
    alias_line = 'alias feek="ANTHROPIC_AUTH_TOKEN=freecc ANTHROPIC_BASE_URL=http://localhost:8082 claude"'

    if bashrc.exists():
        content = bashrc.read_text()
        if "alias feek=" not in content and "free-code" not in content:
            with open(bashrc, "a") as f:
                f.write(f"\n# Free-Code alias\n{alias_line}\n")
            print(f"  {GREEN}✓{RESET} Added 'feek' alias to ~/.bashrc")
        else:
            print(f"  {DIM}~ Alias already exists in ~/.bashrc{RESET}")

    # Generate launcher script
    launcher = Path.home() / "run-free-code.sh"
    launcher.write_text(
        '#!/bin/bash\n'
        'export ANTHROPIC_AUTH_TOKEN="freecc"\n'
        'export ANTHROPIC_BASE_URL="http://localhost:8082"\n'
        'claude "$@"\n'
    )
    launcher.chmod(0o755)
    print(f"  {GREEN}✓{RESET} Written {launcher}")

    print()


def step6_print_instructions(valid_keys: dict[str, str]):
    """Step 6: Print next steps."""
    _print_step(6, "Setup Complete!")

    print(f"""
{BOLD}  Quick Start:{RESET}

  1. Start the proxy:
     {CYAN}cd ~/free-code && uv run free-code{RESET}

  2. In a new terminal, launch Claude Code:
     {CYAN}~/run-free-code.sh{RESET}
     {DIM}or: source ~/.bashrc && feek{RESET}

  3. The proxy will auto-discover models and route
     through the best available free provider.

{BOLD}  Providers configured:{RESET} {', '.join(valid_keys.keys()) or 'none yet'}
{BOLD}  .env file:{RESET} ~/free-code/.env
{BOLD}  Claude settings:{RESET} ~/.claude/settings.json

{BOLD}  Need more free API keys?{RESET}
  {CYAN}NVIDIA NIM:{RESET}  https://build.nvidia.com/settings/api-keys
  {CYAN}Groq:{RESET}       https://console.groq.com/keys
  {CYAN}OpenRouter:{RESET}  https://openrouter.ai/keys
  {CYAN}Gemini:{RESET}      https://aistudio.google.com/apikey

{BOLD}  To re-run setup:{RESET} {CYAN}uv run free-code-setup{RESET}
""")


def provider_id_label(pid: str) -> str:
    """Human-readable provider name."""
    names = {
        "nvidia_nim": "NVIDIA NIM",
        "groq": "Groq Cloud",
        "openrouter": "OpenRouter",
        "google_gemini": "Google Gemini",
        "opencode_zen": "OpenCode Zen",
        "deepseek": "DeepSeek",
        "ollama": "Ollama (local)",
    }
    return names.get(pid, pid)


async def run_wizard():
    """Run the full setup wizard."""
    _print_header()

    # Step 1: Scan
    found = step1_scan_keys()

    # Let user add missing keys
    missing = set(PROVIDER_CATALOG.keys()) - set(found.keys()) - {"ollama"}
    if missing:
        print(f"  {DIM}Missing keys for: {', '.join(missing)}{RESET}")
        if _ask_yes_no("  Add API keys manually?", default=False):
            for pid in missing:
                descriptor = PROVIDER_CATALOG[pid]
                url = descriptor.credential_url or ""
                hint = f" (get one at {url})" if url else ""
                key = _ask(f"  {pid} API key{hint}", default="")
                if key:
                    found[pid] = (key, "manual input")

    # Step 2: Validate
    valid_keys = await step2_validate_keys(found)

    # Step 3: Discover models
    models = await step3_discover_models(valid_keys)

    # Step 4: Assign tiers
    assignment = step4_assign_tiers(models)

    # Step 5: Generate config
    step5_generate_config(assignment, valid_keys, models)

    # Step 6: Print instructions
    step6_print_instructions(valid_keys)


def main():
    """Entry point for `free-code-setup` CLI command."""
    try:
        asyncio.run(run_wizard())
    except KeyboardInterrupt:
        print(f"\n\n{YELLOW}Setup cancelled. Run 'free-code-setup' again anytime.{RESET}")
        sys.exit(1)


if __name__ == "__main__":
    main()