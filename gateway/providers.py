"""Provider abstraction over LiteLLM for Gemini (hosted) and Ollama (local)."""

from __future__ import annotations

from dataclasses import dataclass
import os
from typing import Any, Awaitable, Callable, Optional

from gateway.config import ModelSpec


@dataclass
class ProviderResult:
    """Normalized response returned by any LLM provider adapter."""

    content: str
    model: str
    provider: str
    input_tokens: int
    output_tokens: int
    total_tokens: int


ProviderCallable = Callable[
    [ModelSpec, list[dict[str, str]], float, Optional[int], float],
    Awaitable[ProviderResult],
]


class LiteLLMProviderAdapter:
    """Routes completions through LiteLLM for Gemini, Ollama, and future providers."""

    async def complete(
        self,
        spec: ModelSpec,
        messages: list[dict[str, str]],
        *,
        temperature: float = 0.0,
        max_tokens: Optional[int] = None,
        timeout_seconds: float = 20.0,
    ) -> ProviderResult:
        import litellm

        kwargs: dict[str, Any] = {
            "model": spec.litellm_model,
            "messages": messages,
            "timeout": timeout_seconds,
        }
        supported_params = litellm.get_supported_openai_params(model=spec.litellm_model)
        if supported_params is None or "temperature" in supported_params:
            kwargs["temperature"] = temperature
        if max_tokens is not None:
            kwargs["max_tokens"] = max_tokens

        if spec.provider == "gemini":
            api_key = os.environ.get("GEMINI_API_KEY")
            if not api_key:
                raise RuntimeError("GEMINI_API_KEY is not configured.")
            kwargs["api_key"] = api_key
        elif spec.provider == "ollama":
            kwargs["api_base"] = os.environ.get("OLLAMA_API_BASE", "http://127.0.0.1:11434")

        response = await litellm.acompletion(**kwargs)
        choices = getattr(response, "choices", None) or []
        if not choices:
            raise ValueError(f"Provider '{spec.provider}' returned empty choices.")

        message = getattr(choices[0], "message", None)
        content = getattr(message, "content", None) or ""
        usage = getattr(response, "usage", None)
        input_tokens = int(getattr(usage, "prompt_tokens", 0) or 0)
        output_tokens = int(getattr(usage, "completion_tokens", 0) or 0)
        total_tokens = int(getattr(usage, "total_tokens", input_tokens + output_tokens) or 0)

        return ProviderResult(
            content=str(content),
            model=spec.model_id,
            provider=spec.provider,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=total_tokens,
        )
