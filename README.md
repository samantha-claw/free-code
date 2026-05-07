# Free-Code

**One command to free Claude Code.** Auto-discovers free AI APIs, maps models to Claude tiers, and runs a local proxy that Claude Code connects to — all for $0.

```bash
git clone https://github.com/Alishahryar1/free-code.git ~/free-code
cd ~/free-code
bash setup.sh
```

## How It Works

```
Claude Code CLI
    │ ANTHROPIC_BASE_URL=http://localhost:8082
    ▼
free-code proxy (FastAPI on :8082)
    │ Translates Anthropic API → OpenAI / native Anthropic
    │ Auto-discovers models from all configured providers
    │ Graceful failover between providers
    ▼
┌─────────────────┬─────────────────┬──────────────────┐
│   NVIDIA NIM    │      Groq       │    OpenRouter    │
│   (free tier)   │   (free tier)   │   (free models)  │
└─────────────────┴─────────────────┴──────────────────┘
        ...plus Google Gemini, OpenCode Zen, DeepSeek, Ollama
```

## Supported Free Providers

| Provider | Free Tier | Models (examples) | Auth |
|----------|-----------|-------------------|------|
| **NVIDIA NIM** | Free credits | DeepSeek V4 Pro, GLM-5.1, Kimi K2.6, Llama 4 | [Get key](https://build.nvidia.com/settings/api-keys) |
| **Groq** | Free tier | Llama 3.3 70B, Mixtral 8x7B, Gemma 2 9B | [Get key](https://console.groq.com/keys) |
| **OpenRouter** | Free models | Gemini 2.5 Flash/Pro, Llama 4, DeepSeek R1 | [Get key](https://openrouter.ai/keys) |
| **Google Gemini** | Free tier | Gemini 2.5 Pro, Gemini 2.5 Flash | [Get key](https://aistudio.google.com/apikey) |
| **OpenCode Zen** | Free | Various models | [OpenCode](https://opencode.ai) |
| **Ollama** | Local (free) | Your local models | None |

## Quick Start

### 1. Install

```bash
# Install uv (fast Python package manager)
curl -LsSf https://astral.sh/uv/install.sh | sh

# Clone and install
git clone https://github.com/Alishahryar1/free-code.git ~/free-code
cd ~/free-code
uv sync
```

### 2. Run Setup Wizard

```bash
uv run free-code-setup
```

The wizard will:
- Scan your system for existing API keys
- Validate each key
- Discover available models from each provider
- Auto-map best models to Opus/Sonnet/Haiku tiers
- Generate `.env` and `~/.claude/settings.json`

### 3. Start the Proxy

```bash
uv run free-code
```

### 4. Launch Claude Code

```bash
# Option A: Use the generated launcher
~/run-free-code.sh

# Option B: Use the shell alias (after sourcing ~/.bashrc)
source ~/.bashrc
feek
```

## Model Tiers

Free-Code automatically maps provider models to Claude Code's model tiers:

| Tier | Best For | Example Backends |
|------|----------|-----------------|
| **Opus** | Complex reasoning, architecture | DeepSeek V4 Pro, DeepSeek R1, Gemini 2.5 Pro |
| **Sonnet** | Balanced coding | GLM-5.1, Llama 3.3 70B, Gemini 2.5 Flash |
| **Haiku** | Fast tasks, iterations | Kimi K2.6, Llama 3.1 8B, Gemma 2 9B |

You can customize these in `.env`:
```bash
MODEL_OPUS=nvidia_nim/deepseek-ai/deepseek-v4-pro
MODEL_SONNET=groq/llama-3.3-70b-versatile
MODEL_HAIKU=nvidia_nim/moonshotai/kimi-k2.6
```

## Failover

If your primary provider goes down or hits rate limits, Free-Code automatically fails over:

```bash
# In .env:
FAILOVER_ENABLED=true
PROVIDER_PRIORITY=nvidia_nim,groq,openrouter,google_gemini
```

Health checks run on startup and after every request. Unhealthy providers enter cooldown with exponential backoff.

## Configuration

All config lives in `.env` in the project directory:

```bash
# API Keys
NVIDIA_NIM_API_KEY=nvapi-...
GROQ_API_KEY=gsk_...
OPENROUTER_API_KEY=sk-or-...
GEMINI_API_KEY=AIza...

# Server
PORT=8082
ANTHROPIC_AUTH_TOKEN=freecc

# Thinking (extended reasoning)
ENABLE_MODEL_THINKING=true
```

Claude Code settings are written to `~/.claude/settings.json` automatically.

## Commands

| Command | Description |
|---------|-------------|
| `free-code` | Start the proxy server |
| `free-code-setup` | Run the interactive setup wizard |
| `uv run free-code` | Start (uv) |
| `uv run free-code-setup` | Setup wizard (uv) |

## Manual Config

If you prefer to configure manually, copy the template:

```bash
cp templates/.env.example .env
# Edit .env with your API keys
uv run free-code
```

## Troubleshooting

**"No models available"**
- Check your API keys in `.env`
- Run `free-code-setup` to re-validate
- Ensure at least one provider has a valid key

**"Connection refused" on port 8082**
- Make sure the proxy is running: `uv run free-code`
- Check for port conflicts: `lsof -i :8082`

**Provider returns errors**
- Free tiers have rate limits. The failover system will route around them.
- Check `curl http://localhost:8082/health` for provider status.

**NVIDIA NIM: "Model not found"**
- NVIDIA rotates available models. Run `free-code-setup` to re-discover.
- Check available models at: https://build.nvidia.com/explore/discover

## Development

```bash
uv sync --extra dev
uv run pytest
```

## License

MIT — use it, modify it, share it.

## Credits

Inspired by [free-claude-code](https://github.com/Alishahryar1/free-claude-code). Built to make free AI coding accessible to everyone.