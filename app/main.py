
"""FastAPI application and endpoint registration for AgentShield."""

import logging
import time
import hmac
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app import APP_VERSION
from app.agent import investigate_incident
from app.approvals import (
    create_approval,
    init_approvals,
    reject_approval,
)
from app.database import get_active_incidents_from_state, get_app_state, init_db
from app.diagnostics import (
    get_application_status,
    get_database_health,
    get_deployments,
    get_health_summary,
    get_logs,
    get_metrics,
)
from app.logging_config import configure_logging
from app.models import (
    ApplicationStatusResponse,
    DatabaseHealthResponse,
    DeploymentsResponse,
    HealthResponse,
    IncidentActionResponse,
    LogsResponse,
    MetricsResponse,
    ResetResponse,
    ScenarioName,
)
from app.observability import (
    get_investigation_metrics,
    init_investigation_metrics,
    record_investigation,
)
from app.remediation import execute_remediation
from telemetry.otel import instrument_fastapi_app
from platform_db.repository import record_incident_record
from platform_db.session import init_platform_db
from app.scenarios import (
    activate_scenario,
    execute_demo_request,
    reset_all_scenarios,
)


logger = logging.getLogger(__name__)


class ApprovalRequest(BaseModel):
    incident: str
    action: str


class RejectionRequest(BaseModel):
    approval_id: str


class ExecutionRequest(BaseModel):
    approval_id: str


class RagIngestRequest(BaseModel):
    source_uri: str = Field(min_length=1, max_length=256)
    title: str = Field(min_length=1, max_length=256)
    category: str = Field(default="operations", min_length=1, max_length=64)
    content: str = Field(min_length=1)


class RagQueryRequest(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    top_k: int = Field(default=3, ge=1, le=10)
    category: Optional[str] = None


def _audit_safe(
    *,
    actor: str,
    event_type: str,
    resource: str,
    action: str,
    decision: str,
    details: Optional[dict] = None,
) -> None:
    """Best-effort audit event persistence without breaking core request flow."""
    try:
        from gateway.auth import record_audit_event
        from platform_db.session import init_platform_db

        engine = init_platform_db()
        record_audit_event(
            engine,
            actor=actor,
            event_type=event_type,
            resource=resource,
            action=action,
            decision=decision,
            details=details or {},
        )
    except Exception:
        logger.debug("Audit event skipped", exc_info=True)


def _get_db_path(request: Request) -> Path:
    return request.app.state.db_path




def _persist_platform_incident(
    application: FastAPI,
    db_path: Path,
    *,
    status: str,
    duration_ms: float,
    diagnosis: Optional[dict] = None,
    model: Optional[str] = None,
    error_type: Optional[str] = None,
    trace_id: Optional[str] = None,
) -> None:
    """Best-effort persistence of investigation outcomes in schema-isolated platform DB."""
    try:
        state = get_app_state(db_path)
        active = get_active_incidents_from_state(state)
        scenario = ",".join(active) if active else "unspecified"
        record_incident_record(
            application.state.platform_engine,
            scenario=scenario,
            status=status,
            duration_ms=duration_ms,
            diagnosis=diagnosis,
            model=model,
            error_type=error_type,
            trace_id=trace_id,
        )
    except Exception:
        logger.exception("Could not persist platform incident record")

def create_app(db_path: Optional[Path | str] = None) -> FastAPI:
    """Create and configure the AgentShield FastAPI application."""

    configure_logging()

    initialized_db = init_db(db_path)
    init_approvals(initialized_db)
    init_investigation_metrics(initialized_db)

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        application.state.db_path = init_db(db_path)

        init_approvals(application.state.db_path)
        init_investigation_metrics(application.state.db_path)

        yield

    application = FastAPI(
        title="AgentShield Sample Application",
        description=(
            "Incident-simulation API with a secure AI investigation agent "
            "and approval-gated remediation."
        ),
        version=APP_VERSION,
        lifespan=lifespan,
    )
    instrument_fastapi_app(application, "agentshield.application.http")

    @application.middleware("http")
    async def protect_api(request: Request, call_next):
        if request.url.path.startswith("/api/"):
            expected_token = os.environ.get("AGENTSHIELD_API_TOKEN")

            if (
                os.environ.get("AGENTSHIELD_ENV") == "production"
                and not expected_token
            ):
                return JSONResponse(
                    status_code=503,
                    content={"detail": "API authentication is not configured"},
                )

            if expected_token:
                authorization = request.headers.get("Authorization", "")
                supplied_token = (
                    authorization.removeprefix("Bearer ").strip()
                    if authorization.startswith("Bearer ")
                    else ""
                )

                if not hmac.compare_digest(supplied_token, expected_token):
                    return JSONResponse(
                        status_code=401,
                        content={"detail": "Unauthorized"},
                    )

        if (
            os.environ.get("AGENTSHIELD_DISABLE_REMEDIATION", "").lower()
            == "true"
            and (
                request.url.path in {
                    "/api/approvals",
                    "/api/approvals/reject",
                    "/api/remediation/execute",
                    "/api/reset",
    }
    or request.url.path.startswith("/api/incidents/")
    )
        ):
            return JSONResponse(
                status_code=503,
                content={"detail": "Remediation is disabled in hosted demo mode"},
            )

        return await call_next(request)

    application.state.db_path = initialized_db
    application.state.platform_engine = init_platform_db()

    @application.get(
        "/health",
        response_model=HealthResponse,
        tags=["Health"],
    )
    def health(request: Request) -> HealthResponse:
        return get_health_summary(_get_db_path(request))

    @application.get(
        "/api/status",
        response_model=ApplicationStatusResponse,
        tags=["Diagnostics"],
    )
    def api_status(request: Request) -> ApplicationStatusResponse:
        return get_application_status(_get_db_path(request))

    @application.get(
        "/api/logs",
        response_model=LogsResponse,
        tags=["Diagnostics"],
    )
    def api_logs(
        request: Request,
        limit: int = Query(default=50, ge=1, le=500),
        offset: int = Query(default=0, ge=0),
        severity: Optional[str] = Query(default=None),
    ) -> LogsResponse:
        return get_logs(
            _get_db_path(request),
            limit=limit,
            offset=offset,
            severity=severity,
        )

    @application.get(
        "/api/metrics",
        response_model=MetricsResponse,
        tags=["Diagnostics"],
    )
    def api_metrics(request: Request) -> MetricsResponse:
        return get_metrics(_get_db_path(request))

    @application.get(
        "/api/database/health",
        response_model=DatabaseHealthResponse,
        tags=["Diagnostics"],
    )
    def api_database_health(request: Request) -> DatabaseHealthResponse:
        return get_database_health(_get_db_path(request))

    @application.get(
        "/api/deployments",
        response_model=DeploymentsResponse,
        tags=["Diagnostics"],
    )
    def api_deployments(
        request: Request,
        limit: int = Query(default=50, ge=1, le=200),
    ) -> DeploymentsResponse:
        return get_deployments(_get_db_path(request), limit=limit)

    @application.get(
        "/api/investigations/metrics",
        tags=["AI Investigation"],
    )
    def api_investigation_metrics(request: Request) -> dict:
        return get_investigation_metrics(
            _get_db_path(request)
        )

    @application.get("/api/demo/request", tags=["Demo"])
    async def api_demo_request(request: Request) -> JSONResponse:
        status_code, payload = await execute_demo_request(
            _get_db_path(request)
        )
        return JSONResponse(status_code=status_code, content=payload)

    @application.post(
        "/api/incidents/{scenario}",
        response_model=IncidentActionResponse,
        tags=["Controls"],
    )
    def api_activate_incident(
        scenario: str,
        request: Request,
    ) -> IncidentActionResponse:
        try:
            validated_scenario = ScenarioName(scenario)
        except ValueError as exc:
            valid_values = ", ".join(item.value for item in ScenarioName)
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Invalid scenario '{scenario}'. "
                    f"Valid scenarios: {valid_values}."
                ),
            ) from exc

        return activate_scenario(
            _get_db_path(request),
            validated_scenario,
        )

    @application.post(
        "/api/investigate",
        tags=["AI Investigation"],
    )
    async def api_investigate(request: Request) -> dict:
        started_at = time.perf_counter()
        db_path = _get_db_path(request)

        try:
            result = await investigate_incident(
                db_path=str(db_path)
            )

            duration_ms = (
                time.perf_counter() - started_at
            ) * 1000

            internal_metrics = result.pop(
                "_observability",
                {},
            )

            token_usage = internal_metrics.get(
                "token_usage"
            ) or {}

            try:
                record_investigation(
                    db_path,
                    status="success",
                    duration_ms=duration_ms,
                    model=internal_metrics.get("model"),
                    input_tokens=token_usage.get("input_tokens"),
                    output_tokens=token_usage.get("output_tokens"),
                    total_tokens=token_usage.get("total_tokens"),
                )
            except Exception:
                logger.exception(
                    "Could not persist investigation metrics"
                )

            _persist_platform_incident(
                request.app,
                db_path,
                status="success",
                duration_ms=duration_ms,
                diagnosis=result.get("diagnosis"),
                model=internal_metrics.get("model"),
                trace_id=internal_metrics.get("trace_id"),
            )
            return result

        except Exception as exc:
            duration_ms = (
                time.perf_counter() - started_at
            ) * 1000

            try:
                record_investigation(
                    db_path,
                    status="failure",
                    duration_ms=duration_ms,
                    error_type=type(exc).__name__,
                )
            except Exception:
                logger.exception(
                    "Could not persist failed investigation metrics"
                )

            _persist_platform_incident(
                request.app,
                db_path,
                status="failure",
                duration_ms=duration_ms,
                error_type=type(exc).__name__,
            )

            logger.exception(
                "AgentShield incident investigation failed"
            )

            raise HTTPException(
                status_code=500,
                detail=(
                    "Incident investigation failed. "
                    "Check application logs."
                ),
            ) from exc

    @application.post(
        "/api/approvals",
        tags=["Remediation"],
    )
    def api_create_approval(
        payload: ApprovalRequest,
        request: Request,
    ):
        try:
            res = create_approval(
                _get_db_path(request),
                payload.incident,
                payload.action,
            )
            _audit_safe(
                actor="operator",
                event_type="remediation_approval",
                resource=payload.incident,
                action=payload.action,
                decision="approved",
                details={"approval_id": res.get("approval_id")},
            )
            return res
        except ValueError as exc:
            _audit_safe(
                actor="operator",
                event_type="remediation_approval",
                resource=payload.incident,
                action=payload.action,
                decision="denied",
                details={"error": str(exc)},
            )
            raise HTTPException(
                status_code=400,
                detail=str(exc),
            ) from exc

    @application.post(
        "/api/approvals/reject",
        tags=["Remediation"],
    )
    def api_reject_approval(
        payload: RejectionRequest,
        request: Request,
    ):
        rejected = reject_approval(
            _get_db_path(request),
            payload.approval_id,
        )

        if not rejected:
            raise HTTPException(
                status_code=404,
                detail="Pending approval not found",
            )

        _audit_safe(
            actor="operator",
            event_type="remediation_approval",
            resource=payload.approval_id,
            action="reject",
            decision="denied",
        )
        return {"status": "rejected"}

    @application.post(
        "/api/remediation/execute",
        tags=["Remediation"],
    )
    def api_execute_remediation(
        payload: ExecutionRequest,
        request: Request,
    ):
        try:
            res = execute_remediation(
                _get_db_path(request),
                payload.approval_id,
            )
            _audit_safe(
                actor="operator",
                event_type="remediation_execute",
                resource=payload.approval_id,
                action="execute",
                decision="allowed",
                details={"status": res.get("status") if isinstance(res, dict) else "ok"},
            )
            return res
        except ValueError as exc:
            _audit_safe(
                actor="operator",
                event_type="remediation_execute",
                resource=payload.approval_id,
                action="execute",
                decision="denied",
                details={"error": str(exc)},
            )
            raise HTTPException(
                status_code=400,
                detail=str(exc),
            ) from exc
        except Exception as exc:
            _audit_safe(
                actor="operator",
                event_type="remediation_execute",
                resource=payload.approval_id,
                action="execute",
                decision="failed",
                details={"error_type": type(exc).__name__},
            )
            logger.exception(
                "Remediation validation failed"
            )
            raise HTTPException(
                status_code=500,
                detail="Remediation validation failed",
            ) from exc

    @application.get("/metrics", tags=["Observability"])
    def prometheus_metrics() -> Response:
        """Prometheus exposition endpoint for API, Agent, and RAG metrics."""
        from telemetry.metrics import metrics_response_bytes

        payload, content_type = metrics_response_bytes()
        return Response(content=payload, media_type=content_type)

    @application.get("/api/platform/health", tags=["Platform"])
    def api_platform_health() -> dict:
        from platform_db.session import check_platform_db_health, init_platform_db
        from rag.service import RagService

        engine = init_platform_db()
        db_health = check_platform_db_health(engine)
        rag = RagService(engine)
        return {
            "platform_db": db_health,
            "rag_documents_count": len(rag.list_documents()),
            "gateway_url": os.environ.get("AGENTSHIELD_GATEWAY_URL", "embedded"),
        }

    @application.get("/api/platform/rag/documents", tags=["Platform"])
    def api_platform_rag_documents() -> dict:
        from platform_db.session import init_platform_db
        from rag.service import RagService, seed_default_runbooks

        engine = init_platform_db()
        rag = RagService(engine)
        docs = rag.list_documents()
        if not docs:
            seed_default_runbooks(engine)
            docs = rag.list_documents()
        return {"documents": docs}

    @application.post("/api/platform/rag/ingest", tags=["Platform"])
    def api_platform_rag_ingest(payload: RagIngestRequest) -> dict:
        from platform_db.session import init_platform_db
        from rag.service import RagService

        engine = init_platform_db()
        rag = RagService(engine)
        return rag.ingest_document(
            source_uri=payload.source_uri,
            title=payload.title,
            category=payload.category,
            content=payload.content,
            actor="api",
        )

    @application.post("/api/platform/rag/query", tags=["Platform"])
    def api_platform_rag_query(payload: RagQueryRequest) -> dict:
        from platform_db.session import init_platform_db
        from rag.service import RagService, seed_default_runbooks

        engine = init_platform_db()
        rag = RagService(engine)
        if not rag.list_documents():
            seed_default_runbooks(engine)
        chunks = rag.retrieve(payload.query, top_k=payload.top_k, category=payload.category, actor="api")
        return {"chunks": chunks}

    @application.get("/api/platform/audit", tags=["Platform"])
    def api_platform_audit(limit: int = Query(default=50, ge=1, le=200)) -> dict:
        from sqlalchemy import select
        from platform_db.models import AuditEvent
        from platform_db.session import init_platform_db, session_scope

        engine = init_platform_db()
        with session_scope(engine) as session:
            rows = session.scalars(select(AuditEvent).order_by(AuditEvent.id.desc()).limit(limit)).all()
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

    @application.get("/api/platform/evaluations", tags=["Platform"])
    def api_platform_evaluations(limit: int = Query(default=20, ge=1, le=100)) -> dict:
        from sqlalchemy import select
        from platform_db.models import EvaluationRun
        from platform_db.session import init_platform_db, session_scope

        engine = init_platform_db()
        with session_scope(engine) as session:
            rows = session.scalars(select(EvaluationRun).order_by(EvaluationRun.id.desc()).limit(limit)).all()
            return {
                "runs": [
                    {
                        "id": r.id,
                        "mode": r.mode,
                        "suite_name": r.suite_name,
                        "model": r.model,
                        "total_cases": r.total_cases,
                        "passed_cases": r.passed_cases,
                        "pass_rate": r.pass_rate,
                        "total_tokens": r.total_tokens,
                        "estimated_cost_usd": r.estimated_cost_usd,
                        "avg_latency_ms": r.avg_latency_ms,
                        "created_at": r.created_at.isoformat(),
                    }
                    for r in rows
                ]
            }

    @application.get("/api/platform/gateway/usage", tags=["Platform"])
    def api_platform_gateway_usage() -> dict:
        from gateway.service import GatewayService
        from platform_db.session import init_platform_db

        engine = init_platform_db()
        svc = GatewayService(engine)
        return svc.get_usage_summary()

    @application.post(
        "/api/reset",
        response_model=ResetResponse,
        tags=["Controls"],
    )
    def api_reset(request: Request) -> ResetResponse:
        return reset_all_scenarios(_get_db_path(request))

    return application


app = create_app()
