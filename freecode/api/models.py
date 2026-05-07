"""API helper to extract real model id from the prefixed model ref."""

from __future__ import annotations


def strip_provider_prefix(model_ref: str) -> str:
    """Extract raw model id from 'provider/model' form, or return as-is."""
    if "/" in model_ref:
        return model_ref.split("/", 1)[1]
    return model_ref