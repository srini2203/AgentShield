"""Gateway client adapter connecting AgentShield to the centralized LLM Gateway."""

from __future__ import annotations

import json
import os
from typing import Any, Optional

import httpx
from pydantic import BaseModel

from gateway.auth import issue_virtual_key, list_virtual_keys
from gateway.service import GatewayService
from platform_db.session import init_platform_db
from telemetry.otel import inject_trace_headers

ALLOWED_AGENT_MODELS = ["gemini-3.5-flash-lite", "ollama/llama3.2"]

_EMBEDDED_GATEWAY: Optional[GatewayService] = None
_EMBEDDED_AGENT_KEY: Optional[str] = None


def _get_embedded_gateway() -> tuple[GatewayService, str]:
    """Lazily initialize an embedded GatewayService and scoped AgentShield virtual key."""
    global _EMBEDDED_GATEWAY, _EMBEDDED_AGENT_KEY
    if _EMBEDDED_GATEWAY is None:
        engine = init_platform_db()
        _EMBEDDED_GATEWAY = GatewayService(engine)
        existing = [k for k in list_virtual_keys(engine) if k["agent_id"] == "agentshield-investigator" and not k["revoked"]]
        env_key = os.environ.get("AGENTSHIELD_GATEWAY_KEY")
        if env_key:
            _EMBEDDED_AGENT_KEY = env_key
        elif existing and _EMBEDDED_AGENT_KEY:
            pass
        else:
            _, raw_secret = issue_virtual_key(
                engine,
                name="agentshield-investigator-auto",
                agent_id="agentshield-investigator",
                allowed_models=ALLOWED_AGENT_MODELS,
                rate_limit_rpm=120,
                token_budget=500_000,
                spend_budget_usd=5.0,
                actor="platform_bootstrap",
            )
            _EMBEDDED_AGENT_KEY = raw_secret
    assert _EMBEDDED_AGENT_KEY is not None
    return _EMBEDDED_GATEWAY, _EMBEDDED_AGENT_KEY


def _extract_json_object(text: str) -> str:
    """Strip optional markdown code fences around JSON output."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    return cleaned


async def invoke_gateway_structured(
    *,
    model: str,
    system_prompt: str,
    user_prompt: str,
    schema_model: type[BaseModel],
) -> dict[str, Any]:
    """Invoke the centralized LLM Gateway and validate structured Pydantic output."""
    schema_hint = json.dumps(schema_model.model_json_schema(), ensure_ascii=True)
    augmented_system = (
        f"{system_prompt.strip()}\n\n"
        "Respond ONLY with a valid JSON object matching this exact JSON Schema "
        "(no markdown, no extra keys):\n"
        f"{schema_hint}"
    )
    messages = [
        {"role": "system", "content": augmented_system},
        {"role": "user", "content": user_prompt},
    ]

    gateway_url = os.environ.get("AGENTSHIELD_GATEWAY_URL")
    gateway_key = os.environ.get("AGENTSHIELD_GATEWAY_KEY")

    if gateway_url and not gateway_key:
        raise RuntimeError("Remote gateway is configured without a scoped gateway key.")

    if gateway_url and gateway_key:
        headers: dict[str, str] = {"Authorization": f"Bearer {gateway_key}"}
        inject_trace_headers(headers)
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(
                f"{gateway_url.rstrip('/')}/v1/chat/completions",
                headers=headers,
                json={"model": model, "messages": messages, "temperature": 0.0},
            )
            if resp.status_code >= 400:
                raise RuntimeError(f"LLM Gateway returned HTTP {resp.status_code}.")
            gw_result = resp.json()
    else:
        service, scoped_key = _get_embedded_gateway()
        gw_result = await service.chat_completion(
            raw_key=scoped_key,
            model=model,
            messages=messages,
            temperature=0.0,
        )

    raw_text = gw_result["content"]
    parsed_json = json.loads(_extract_json_object(raw_text))
    validated = schema_model.model_validate(parsed_json)

    return {
        "parsed": validated,
        "raw_text": raw_text,
        "token_usage": gw_result.get("usage"),
        "provider": gw_result.get("provider"),
        "model": gw_result.get("model"),
        "fallback_used": gw_result.get("fallback_used", False),
        "estimated_cost_usd": gw_result.get("estimated_cost_usd", 0.0),
        "trace_id": gw_result.get("trace_id"),
    }
