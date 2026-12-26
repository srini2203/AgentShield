"""FastAPI application for the centralized AgentShield LLM Gateway."""

from __future__ import annotations

from contextlib import asynccontextmanager
import hmac
import os
from typing import Any, Optional

from fastapi import FastAPI, Header, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import Engine, select

from gateway.auth import (
    GatewayAuthError,
    authorize_virtual_key,
    issue_virtual_key,
    list_virtual_keys,
    revoke_virtual_key,
)
from gateway.config import DEFAULT_MODEL_REGISTRY, is_ollama_enabled
from gateway.service import GatewayService
from platform_db.models import AuditEvent
from platform_db.session import check_platform_db_health, init_platform_db, session_scope
from telemetry.metrics import metrics_response_bytes
from telemetry.otel import instrument_fastapi_app


class ChatMessage(BaseModel):
    role: str = Field(..., min_length=1, max_length=32)
    content: str = Field(..., min_length=1)


class ChatCompletionRequest(BaseModel):
    model: str = Field(default="gemini-3.5-flash-lite", min_length=1, max_length=128)
    messages: list[ChatMessage] = Field(..., min_length=1)
    temperature: float = Field(default=0.0, ge=0.0, le=2.0)
    max_tokens: Optional[int] = Field(default=None, ge=1, le=8192)
    allow_fallback: bool = True


class IssueKeyRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    agent_id: str = Field(..., min_length=1, max_length=64)
    allowed_models: list[str] = Field(default_factory=lambda: ["gemini-3.5-flash-lite"], min_length=1)
    rate_limit_rpm: int = Field(default=60, ge=1, le=10000)
    token_budget: Optional[int] = Field(default=None, ge=1)
    spend_budget_usd: Optional[float] = Field(default=None, ge=0.0)
    expires_in_days: Optional[int] = Field(default=None, ge=1, le=3650)


def _extract_bearer_token(authorization: Optional[str]) -> Optional[str]:
    if not authorization:
        return None
    if authorization.startswith("Bearer "):
        return authorization.removeprefix("Bearer ").strip()
    return None


def _require_admin(authorization: Optional[str]) -> None:
    expected = os.environ.get("GATEWAY_ADMIN_TOKEN")
    if os.environ.get("AGENTSHIELD_ENV") == "production" and not expected:
        raise HTTPException(status_code=503, detail="Gateway admin authentication is not configured.")
    if expected:
        supplied = _extract_bearer_token(authorization) or ""
        if not hmac.compare_digest(supplied.encode("utf-8"), expected.encode("utf-8")):
            raise HTTPException(status_code=401, detail="Invalid gateway admin token.")


def create_gateway_app(
    *,
    database_url: Optional[str] = None,
    engine: Optional[Engine] = None,
    provider_adapter: Optional[Any] = None,
) -> FastAPI:
    """Create and configure the standalone AgentShield LLM Gateway FastAPI app."""
    db_engine = init_platform_db(database_url=database_url, engine=engine)
    service = GatewayService(db_engine, provider_adapter=provider_adapter)

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        application.state.engine = db_engine
        application.state.gateway_service = service
        yield

    application = FastAPI(
        title="AgentShield LLM Gateway",
        description="Centralized LiteLLM gateway with virtual API keys, budgets, fallback, and observability.",
        version="1.0.0",
        lifespan=lifespan,
    )
    application.state.engine = db_engine
    application.state.gateway_service = service
    instrument_fastapi_app(application, "agentshield.gateway.http")

    @application.get("/health", tags=["Health"])
    def health() -> dict[str, Any]:
        db_status = check_platform_db_health(db_engine)
        return {
            "status": "healthy" if db_status["connected"] else "degraded",
            "database": db_status,
            "providers": {
                "gemini": {"configured": bool(os.environ.get("GEMINI_API_KEY"))},
                "ollama": {"enabled": is_ollama_enabled()},
            },
            "models": list(DEFAULT_MODEL_REGISTRY.keys()),
        }

    @application.get("/metrics", tags=["Observability"])
    def metrics() -> Response:
        payload, content_type = metrics_response_bytes()
        return Response(content=payload, media_type=content_type)

    @application.post("/v1/chat/completions", tags=["Inference"])
    async def v1_chat_completions(
        payload: ChatCompletionRequest,
        request: Request,
        authorization: Optional[str] = Header(default=None),
    ) -> dict[str, Any]:
        raw_key = _extract_bearer_token(authorization)
        try:
            return await service.chat_completion(
                raw_key=raw_key,
                model=payload.model,
                messages=[m.model_dump() for m in payload.messages],
                temperature=payload.temperature,
                max_tokens=payload.max_tokens,
                allow_fallback=payload.allow_fallback,
                trace_headers=request.headers,
            )
        except GatewayAuthError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @application.get("/v1/usage", tags=["Inference"])
    def v1_usage(authorization: Optional[str] = Header(default=None)) -> dict[str, Any]:
        raw_key = _extract_bearer_token(authorization)
        try:
            key_obj = authorize_virtual_key(db_engine, service.rate_limiter, raw_key)
        except GatewayAuthError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
        summary = service.get_usage_summary(agent_id=key_obj.agent_id)
        return {
            "agent_id": key_obj.agent_id,
            "key_id": key_obj.id,
            "tokens_used": key_obj.tokens_used,
            "token_budget": key_obj.token_budget,
            "spend_usd": round(key_obj.spend_usd, 6),
            "spend_budget_usd": key_obj.spend_budget_usd,
            "summary": summary,
        }

    # --- Administrative Endpoints (separated from agent inference) ---

    @application.post("/admin/keys", tags=["Admin"])
    def admin_issue_key(
        payload: IssueKeyRequest,
        authorization: Optional[str] = Header(default=None),
    ) -> dict[str, Any]:
        _require_admin(authorization)
        meta, raw_secret = issue_virtual_key(
            db_engine,
            name=payload.name,
            agent_id=payload.agent_id,
            allowed_models=payload.allowed_models,
            rate_limit_rpm=payload.rate_limit_rpm,
            token_budget=payload.token_budget,
            spend_budget_usd=payload.spend_budget_usd,
            expires_in_days=payload.expires_in_days,
        )
        return {"key": meta, "secret": raw_secret}

    @application.get("/admin/keys", tags=["Admin"])
    def admin_list_keys(authorization: Optional[str] = Header(default=None)) -> dict[str, Any]:
        _require_admin(authorization)
        return {"keys": list_virtual_keys(db_engine)}

    @application.post("/admin/keys/{key_id}/revoke", tags=["Admin"])
    def admin_revoke_key(
        key_id: str,
        authorization: Optional[str] = Header(default=None),
    ) -> dict[str, Any]:
        _require_admin(authorization)
        revoked = revoke_virtual_key(db_engine, key_id)
        if not revoked:
            raise HTTPException(status_code=404, detail="Virtual key not found.")
        return {"id": key_id, "revoked": True}

    @application.get("/admin/usage", tags=["Admin"])
    def admin_usage(authorization: Optional[str] = Header(default=None)) -> dict[str, Any]:
        _require_admin(authorization)
        return service.get_usage_summary()

    @application.get("/admin/audit", tags=["Admin"])
    def admin_audit(
        limit: int = 50,
        authorization: Optional[str] = Header(default=None),
    ) -> dict[str, Any]:
        _require_admin(authorization)
        with session_scope(db_engine) as session:
            rows = session.scalars(
                select(AuditEvent).order_by(AuditEvent.id.desc()).limit(min(max(limit, 1), 200))
            ).all()
            return {
                "events": [
                    {
                        "id": r.id,
                        "actor": r.actor,
                        "event_type": r.event_type,
                        "resource": r.resource,
                        "action": r.action,
                        "decision": r.decision,
                        "details": r.details,
                        "trace_id": r.trace_id,
                        "created_at": r.created_at.isoformat(),
                    }
                    for r in rows
                ]
            }

    return application


app = create_gateway_app()
