"""Gateway model registry, provider routing, and cost configuration."""

from __future__ import annotations

from dataclasses import dataclass
import os
from typing import Optional


@dataclass(frozen=True)
class ModelSpec:
    """Configuration for a supported model route."""

    model_id: str
    provider: str
    litellm_model: str
    input_cost_per_1m: float
    output_cost_per_1m: float
    fallback_model: Optional[str] = None


DEFAULT_MODEL_REGISTRY: dict[str, ModelSpec] = {
    "gemini-2.5-flash-lite": ModelSpec(
        model_id="gemini-2.5-flash-lite",
        provider="gemini",
        litellm_model="gemini/gemini-2.5-flash-lite",
        input_cost_per_1m=0.075,
        output_cost_per_1m=0.30,
        fallback_model="ollama/llama3.2",
    ),
    "gemini-3.5-flash-lite": ModelSpec(
        model_id="gemini-3.5-flash-lite",
        provider="gemini",
        litellm_model="gemini/gemini-3.5-flash-lite",
        input_cost_per_1m=0.075,
        output_cost_per_1m=0.30,
        fallback_model="ollama/llama3.2",
    ),
    "gemini-2.5-flash": ModelSpec(
        model_id="gemini-2.5-flash",
        provider="gemini",
        litellm_model="gemini/gemini-2.5-flash",
        input_cost_per_1m=0.15,
        output_cost_per_1m=0.60,
        fallback_model="ollama/llama3.2",
    ),
    "ollama/llama3.2": ModelSpec(
        model_id="ollama/llama3.2",
        provider="ollama",
        litellm_model="ollama/llama3.2",
        input_cost_per_1m=0.0,
        output_cost_per_1m=0.0,
        fallback_model=None,
    ),
}


def resolve_model_spec(model_name: str) -> ModelSpec:
    """Resolve a requested model name or alias to its ModelSpec."""
    normalized = model_name.strip()
    if normalized in DEFAULT_MODEL_REGISTRY:
        return DEFAULT_MODEL_REGISTRY[normalized]
    if normalized.startswith("gemini/"):
        short = normalized.split("/", 1)[1]
        if short in DEFAULT_MODEL_REGISTRY:
            return DEFAULT_MODEL_REGISTRY[short]
        return ModelSpec(
            model_id=normalized,
            provider="gemini",
            litellm_model=normalized,
            input_cost_per_1m=0.15,
            output_cost_per_1m=0.60,
            fallback_model="ollama/llama3.2",
        )
    if normalized.startswith("ollama/"):
        return ModelSpec(
            model_id=normalized,
            provider="ollama",
            litellm_model=normalized,
            input_cost_per_1m=0.0,
            output_cost_per_1m=0.0,
            fallback_model=None,
        )
    raise ValueError(f"Unsupported or unregistered model: '{model_name}'")


def estimate_cost_usd(spec: ModelSpec, input_tokens: int, output_tokens: int) -> float:
    """Estimate USD inference cost from token counts."""
    cost = (
        (max(0, input_tokens) / 1_000_000.0) * spec.input_cost_per_1m
        + (max(0, output_tokens) / 1_000_000.0) * spec.output_cost_per_1m
    )
    return round(cost, 8)


def is_ollama_enabled() -> bool:
    """Return True if optional local Ollama provider is enabled via environment."""
    return os.environ.get("OLLAMA_ENABLED", "false").lower() == "true"
