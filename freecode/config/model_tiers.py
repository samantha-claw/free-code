"""Auto-map discovered models to Claude Opus/Sonnet/Haiku tiers.

Tier assignment is based on model capability signals: parameter count, benchmark
hints, provider reputation, and whether the model supports extended thinking.
"""

from __future__ import annotations

from dataclasses import dataclass, field

# Tier labels
OPUS = "opus"
SONNET = "sonnet"
HAIKU = "haiku"

# Well-known model tier assignments (provider/model -> tier).
# These override any heuristic. Add new models here as they appear.
KNOWN_TIERS: dict[str, str] = {
    # NVIDIA NIM
    "nvidia_nim/deepseek-ai/deepseek-v4-pro": OPUS,
    "nvidia_nim/deepseek-ai/deepseek-r1": OPUS,
    "nvidia_nim/z-ai/glm-5.1": SONNET,
    "nvidia_nim/z-ai/glm-5.0": SONNET,
    "nvidia_nim/moonshotai/kimi-k2.6": HAIKU,
    "nvidia_nim/moonshotai/kimi-k2.5": HAIKU,
    "nvidia_nim/meta/llama-4-maverick-17b-128e-instruct": SONNET,
    "nvidia_nim/meta/llama-4-scout-17b-16e-instruct": HAIKU,
    "nvidia_nim/qwen/qwen3-235b-a22b": OPUS,
    "nvidia_nim/qwen/qwq-32b": SONNET,
    "nvidia_nim/nvidia/nemotron-5-30b-instruct": SONNET,
    # Groq
    "groq/llama-3.3-70b-versatile": SONNET,
    "groq/llama-3.1-8b-instant": HAIKU,
    "groq/mixtral-8x7b-32768": SONNET,
    "groq/gemma2-9b-it": HAIKU,
    "groq/deepseek-r1-distill-llama-70b": OPUS,
    "groq/qwen-qwq-32b": SONNET,
    # OpenRouter free models
    "openrouter/google/gemini-2.5-flash:free": HAIKU,
    "openrouter/google/gemini-2.5-pro:free": SONNET,
    "openrouter/meta-llama/llama-4-maverick:free": SONNET,
    "openrouter/deepseek/deepseek-r1:free": OPUS,
    "openrouter/qwen/qwen3.6-plus-preview:free": SONNET,
    "openrouter/nvidia/nemotron-3-super-120b-a12b:free": OPUS,
    "openrouter/stepfun/step-3.5-flash:free": HAIKU,
    # Google Gemini
    "google_gemini/gemini-2.5-pro": OPUS,
    "google_gemini/gemini-2.5-flash": SONNET,
    "google_gemini/gemini-2.0-flash": HAIKU,
    # DeepSeek
    "deepseek/deepseek-reasoner": OPUS,
    "deepseek/deepseek-chat": SONNET,
}


@dataclass
class TierAssignment:
    opus: str | None = None
    sonnet: str | None = None
    haiku: str | None = None

    def for_tier(self, tier: str) -> str | None:
        if tier == OPUS:
            return self.opus
        if tier == SONNET:
            return self.sonnet
        if tier == HAIKU:
            return self.haiku
        return None

    def to_dict(self) -> dict[str, str | None]:
        return {"opus": self.opus, "sonnet": self.sonnet, "haiku": self.haiku}


# Heuristic signals for unknown models (higher = more likely top-tier)
def _opus_signals(model_id: str) -> int:
    """Return a score for Opus-tier candidacy. Higher = more likely."""
    score = 0
    lower = model_id.lower()
    if any(k in lower for k in ("r1", "reasoner", "deepseek-v4", "nemotron-3-super")):
        score += 10
    if any(k in lower for k in ("235b", "120b", "671b", "405b")):
        score += 8
    if "pro" in lower:
        score += 4
    if "thinking" in lower or "reasoning" in lower:
        score += 3
    return score


def _sonnet_signals(model_id: str) -> int:
    """Return a score for Sonnet-tier candidacy."""
    score = 0
    lower = model_id.lower()
    if any(k in lower for k in ("70b", "32b", "maverick", "glm-5", "qwq")):
        score += 6
    if "flash" in lower:
        score -= 2
    return score


def assign_tiers(
    available_models: dict[str, list[str]],  # provider_id -> [model_id]
    *,
    preferred: dict[str, str] | None = None,
) -> TierAssignment:
    """Assign the best available models to Opus/Sonnet/Haiku tiers.

    Args:
        available_models: Mapping of provider_id to list of model_ids.
        preferred: Optional user overrides per tier, e.g. {"opus": "groq/llama-3.3-70b"}.

    Returns:
        TierAssignment with the best model for each tier.
    """
    assignment = TierAssignment()
    user_opus = preferred.get("opus") if preferred else None
    user_sonnet = preferred.get("sonnet") if preferred else None
    user_haiku = preferred.get("haiku") if preferred else None

    # Collect all known models
    candidates: dict[str, list[tuple[str, str]]] = {OPUS: [], SONNET: [], HAIKU: []}
    for provider_id, models in available_models.items():
        for model_id in models:
            ref = f"{provider_id}/{model_id}"
            # User override
            if ref == user_opus:
                assignment.opus = ref
            if ref == user_sonnet:
                assignment.sonnet = ref
            if ref == user_haiku:
                assignment.haiku = ref

            tier = KNOWN_TIERS.get(ref)
            if tier is None:
                # Heuristic assignment
                opus_score = _opus_signals(model_id)
                sonnet_score = _sonnet_signals(model_id)
                if opus_score >= 8:
                    tier = OPUS
                elif sonnet_score >= 4 or opus_score >= 4:
                    tier = SONNET
                else:
                    tier = HAIKU

            candidates[tier].append((ref, model_id))

    # Fill unassigned tiers with best available
    for tier in (OPUS, SONNET, HAIKU):
        if assignment.for_tier(tier) is not None:
            continue
        if candidates[tier]:
            # Pick first (order determined by provider priority already)
            assignment_dict = {
                OPUS: "opus",
                SONNET: "sonnet",
                HAIKU: "haiku",
            }
            setattr(assignment, assignment_dict[tier], candidates[tier][0][0])

    # Fallback: if a tier is still empty, borrow from adjacent tier
    if assignment.opus is None and assignment.sonnet is not None:
        assignment.opus = assignment.sonnet
    if assignment.sonnet is None and assignment.opus is not None:
        assignment.sonnet = assignment.opus
    if assignment.haiku is None:
        assignment.haiku = assignment.sonnet or assignment.opus

    return assignment