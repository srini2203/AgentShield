
"""FastAPI application and endpoint registration for AgentShield."""

import logging
import time
import hmac
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app import APP_VERSION
from app.agent import investigate_incident
from app.approvals import (
    create_approval,
    init_approvals,
    reject_approval,
)
from app.database import init_db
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
from app.rag.pipeline import get_knowledge_status, search_knowledge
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


class RAGSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    top_k: int = Field(default=4, ge=1, le=10)


def _get_db_path(request: Request) -> Path:
    return request.app.state.db_path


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

    @application.get("/api/rag/status", tags=["RAG"])
    def api_rag_status() -> dict:
        """Return vector collection status without exposing document content."""
        try:
            return get_knowledge_status()
        except Exception as exc:
            logger.exception("Could not read RAG knowledge status")
            raise HTTPException(
                status_code=503,
                detail="RAG knowledge store is unavailable.",
            ) from exc

    @application.post("/api/rag/search", tags=["RAG"])
    def api_rag_search(payload: RAGSearchRequest) -> dict:
        """Search indexed knowledge using the authenticated API."""
        try:
            matches = search_knowledge(payload.query, top_k=payload.top_k)
            return {"matches": matches, "count": len(matches)}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            logger.exception("RAG search failed")
            raise HTTPException(
                status_code=503,
                detail="RAG search is temporarily unavailable.",
            ) from exc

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
            return create_approval(
                _get_db_path(request),
                payload.incident,
                payload.action,
            )
        except ValueError as exc:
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
            return execute_remediation(
                _get_db_path(request),
                payload.approval_id,
            )
        except ValueError as exc:
            raise HTTPException(
                status_code=400,
                detail=str(exc),
            ) from exc
        except Exception as exc:
            logger.exception(
                "Remediation validation failed"
            )
            raise HTTPException(
                status_code=500,
                detail="Remediation validation failed",
            ) from exc

    @application.post(
        "/api/reset",
        response_model=ResetResponse,
        tags=["Controls"],
    )
    def api_reset(request: Request) -> ResetResponse:
        return reset_all_scenarios(_get_db_path(request))

    return application


app = create_app()
