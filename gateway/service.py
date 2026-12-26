"""Core LLM Gateway orchestration: auth, retries, fallback, budgets, and telemetry."""

from __future__ import annotations

import asyncio
from typing import Any, Mapping, Optional
import time

from sqlalchemy import Engine, func, select

from gateway.auth import (
    GatewayAuthError,
    SlidingWindowRateLimiter,
    authorize_virtual_key,
    record_audit_event,
)
from gateway.config import estimate_cost_usd, is_ollama_enabled, resolve_model_spec
from gateway.providers import LiteLLMProviderAdapter, ProviderResult
from platform_db.models import GatewayUsageRecord, VirtualApiKey
from platform_db.session import session_scope
from telemetry.metrics import (
    GATEWAY_ESTIMATED_COST_USD_TOTAL,
    GATEWAY_FALLBACKS_TOTAL,
    GATEWAY_PROVIDER_ERRORS_TOTAL,
    GATEWAY_RATE_LIMIT_REJECTIONS_TOTAL,
    GATEWAY_REQUEST_DURATION_SECONDS,
    GATEWAY_REQUESTS_TOTAL,
    GATEWAY_RETRIES_TOTAL,
    GATEWAY_TOKENS_TOTAL,
)
from telemetry.otel import current_trace_id_hex, extract_trace_context, get_tracer


class GatewayService:
    """Centralized LLM Gateway service with retries, fallback, and accounting."""

    def __init__(
        self,
        engine: Engine,
        *,
        provider_adapter: Optional[Any] = None,
        rate_limiter: Optional[SlidingWindowRateLimiter] = None,
        max_retries: int = 2,
        base_backoff_seconds: float = 0.05,
        timeout_seconds: float = 20.0,
    ) -> None:
        self.engine = engine
        self.provider_adapter = provider_adapter or LiteLLMProviderAdapter()
        self.rate_limiter = rate_limiter or SlidingWindowRateLimiter()
        self.max_retries = max_retries
        self.base_backoff_seconds = base_backoff_seconds
        self.timeout_seconds = timeout_seconds

    async def chat_completion(
        self,
        *,
        raw_key: Optional[str],
        model: str,
        messages: list[dict[str, str]],
        temperature: float = 0.0,
        max_tokens: Optional[int] = None,
        allow_fallback: bool = True,
        trace_headers: Optional[Mapping[str, str]] = None,
    ) -> dict[str, Any]:
        """Execute an authenticated, metered, and resilient LLM completion."""
        tracer = get_tracer("agentshield.gateway")
        ctx = extract_trace_context(trace_headers) if trace_headers else None

        with tracer.start_as_current_span("gateway.chat_completion", context=ctx) as span:
            trace_id = current_trace_id_hex()
            started = time.perf_counter()

            try:
                spec = resolve_model_spec(model)
            except ValueError as exc:
                raise GatewayAuthError(str(exc), status_code=400, reason="invalid_model") from exc

            try:
                key_obj = authorize_virtual_key(
                    self.engine,
                    self.rate_limiter,
                    raw_key,
                    requested_model=spec.model_id,
                    trace_id=trace_id,
                )
            except GatewayAuthError as exc:
                GATEWAY_RATE_LIMIT_REJECTIONS_TOTAL.labels(
                    agent_id="unknown", reason=exc.reason
                ).inc()
                raise

            if spec.provider == "ollama" and not is_ollama_enabled():
                raise GatewayAuthError("Ollama provider is disabled.", status_code=403, reason="provider_disabled")

            span.set_attribute("agentshield.agent_id", key_obj.agent_id)
            span.set_attribute("agentshield.model", spec.model_id)
            span.set_attribute("agentshield.provider", spec.provider)

            retry_count = 0
            fallback_used = False
            active_spec = spec
            last_error: Optional[Exception] = None
            result: Optional[ProviderResult] = None

            for attempt in range(self.max_retries + 1):
                try:
                    result = await self.provider_adapter.complete(
                        active_spec,
                        messages,
                        temperature=temperature,
                        max_tokens=max_tokens,
                        timeout_seconds=self.timeout_seconds,
                    )
                    break
                except Exception as exc:
                    last_error = exc
                    GATEWAY_PROVIDER_ERRORS_TOTAL.labels(
                        provider=active_spec.provider,
                        error_type=type(exc).__name__,
                    ).inc()
                    if attempt < self.max_retries:
                        retry_count += 1
                        GATEWAY_RETRIES_TOTAL.labels(
                            provider=active_spec.provider,
                            model=active_spec.model_id,
                        ).inc()
                        await asyncio.sleep(self.base_backoff_seconds * (2**attempt))

            # Automatic fallback to secondary provider if primary exhausted retries
            if (
                result is None
                and allow_fallback
                and spec.fallback_model
                and spec.fallback_model in key_obj.allowed_models
                and (is_ollama_enabled() or not isinstance(self.provider_adapter, LiteLLMProviderAdapter))
            ):
                fallback_spec = resolve_model_spec(spec.fallback_model)
                fallback_used = True
                GATEWAY_FALLBACKS_TOTAL.labels(
                    primary_model=spec.model_id,
                    fallback_model=fallback_spec.model_id,
                ).inc()
                try:
                    active_spec = fallback_spec
                    result = await self.provider_adapter.complete(
                        fallback_spec,
                        messages,
                        temperature=temperature,
                        max_tokens=max_tokens,
                        timeout_seconds=self.timeout_seconds,
                    )
                except Exception as exc:
                    last_error = exc
                    GATEWAY_PROVIDER_ERRORS_TOTAL.labels(
                        provider=fallback_spec.provider,
                        error_type=type(exc).__name__,
                    ).inc()

            latency_ms = round((time.perf_counter() - started) * 1000.0, 3)

            if result is None:
                GATEWAY_REQUESTS_TOTAL.labels(
                    agent_id=key_obj.agent_id,
                    model=active_spec.model_id,
                    provider=active_spec.provider,
                    status="error",
                ).inc()
                GATEWAY_REQUEST_DURATION_SECONDS.labels(
                    model=active_spec.model_id,
                    provider=active_spec.provider,
                ).observe(latency_ms / 1000.0)
                with session_scope(self.engine) as session:
                    session.add(
                        GatewayUsageRecord(
                            key_id=key_obj.id,
                            agent_id=key_obj.agent_id,
                            model=active_spec.model_id,
                            provider=active_spec.provider,
                            status="error",
                            fallback_used=fallback_used,
                            retry_count=retry_count,
                            latency_ms=latency_ms,
                            error_type=type(last_error).__name__ if last_error else "ProviderError",
                            trace_id=trace_id,
                        )
                    )
                record_audit_event(
                    self.engine,
                    actor=key_obj.agent_id,
                    event_type="gateway_inference",
                    resource=active_spec.model_id,
                    action="chat_completion",
                    decision="failed",
                    details={"error_type": type(last_error).__name__ if last_error else "Unknown"},
                    trace_id=trace_id,
                )
                raise RuntimeError("LLM provider request failed.")

            cost_usd = estimate_cost_usd(
                active_spec, result.input_tokens, result.output_tokens
            )

            with session_scope(self.engine) as session:
                session.add(
                    GatewayUsageRecord(
                        key_id=key_obj.id,
                        agent_id=key_obj.agent_id,
                        model=result.model,
                        provider=result.provider,
                        status="success",
                        fallback_used=fallback_used,
                        retry_count=retry_count,
                        latency_ms=latency_ms,
                        input_tokens=result.input_tokens,
                        output_tokens=result.output_tokens,
                        total_tokens=result.total_tokens,
                        estimated_cost_usd=cost_usd,
                        trace_id=trace_id,
                    )
                )
                db_key = session.get(VirtualApiKey, key_obj.id)
                if db_key is not None:
                    db_key.tokens_used += result.total_tokens
                    db_key.spend_usd += cost_usd

            record_audit_event(
                self.engine,
                actor=key_obj.agent_id,
                event_type="gateway_inference",
                resource=result.model,
                action="chat_completion",
                decision="allowed",
                details={
                    "provider": result.provider,
                    "fallback_used": fallback_used,
                    "retry_count": retry_count,
                    "total_tokens": result.total_tokens,
                },
                trace_id=trace_id,
            )

            GATEWAY_REQUESTS_TOTAL.labels(
                agent_id=key_obj.agent_id,
                model=result.model,
                provider=result.provider,
                status="success",
            ).inc()
            GATEWAY_REQUEST_DURATION_SECONDS.labels(
                model=result.model,
                provider=result.provider,
            ).observe(latency_ms / 1000.0)
            GATEWAY_TOKENS_TOTAL.labels(
                agent_id=key_obj.agent_id,
                model=result.model,
                token_type="input",
            ).inc(result.input_tokens)
            GATEWAY_TOKENS_TOTAL.labels(
                agent_id=key_obj.agent_id,
                model=result.model,
                token_type="output",
            ).inc(result.output_tokens)
            GATEWAY_ESTIMATED_COST_USD_TOTAL.labels(
                agent_id=key_obj.agent_id,
                model=result.model,
            ).inc(cost_usd)

            return {
                "content": result.content,
                "model": result.model,
                "provider": result.provider,
                "fallback_used": fallback_used,
                "retry_count": retry_count,
                "latency_ms": latency_ms,
                "usage": {
                    "input_tokens": result.input_tokens,
                    "output_tokens": result.output_tokens,
                    "total_tokens": result.total_tokens,
                },
                "estimated_cost_usd": cost_usd,
                "trace_id": trace_id,
            }

    def get_usage_summary(self, agent_id: Optional[str] = None) -> dict[str, Any]:
        """Return aggregated gateway usage, fallback, and cost statistics."""
        with session_scope(self.engine) as session:
            stmt = select(
                func.count(GatewayUsageRecord.id),
                func.coalesce(func.sum(GatewayUsageRecord.total_tokens), 0),
                func.coalesce(func.sum(GatewayUsageRecord.estimated_cost_usd), 0.0),
                func.coalesce(func.avg(GatewayUsageRecord.latency_ms), 0.0),
            )
            if agent_id:
                stmt = stmt.where(GatewayUsageRecord.agent_id == agent_id)
            total_reqs, total_tokens, total_cost, avg_latency = session.execute(stmt).one()

            fallback_stmt = select(func.count(GatewayUsageRecord.id)).where(
                GatewayUsageRecord.fallback_used.is_(True)
            )
            if agent_id:
                fallback_stmt = fallback_stmt.where(GatewayUsageRecord.agent_id == agent_id)
            fallback_count = session.scalar(fallback_stmt) or 0

            error_stmt = select(func.count(GatewayUsageRecord.id)).where(
                GatewayUsageRecord.status == "error"
            )
            if agent_id:
                error_stmt = error_stmt.where(GatewayUsageRecord.agent_id == agent_id)
            error_count = session.scalar(error_stmt) or 0

        return {
            "total_requests": int(total_reqs or 0),
            "error_count": int(error_count),
            "fallback_count": int(fallback_count),
            "total_tokens": int(total_tokens or 0),
            "estimated_cost_usd": round(float(total_cost or 0.0), 6),
            "avg_latency_ms": round(float(avg_latency or 0.0), 3),
        }
