"""Persistence helpers for platform-owned incident records."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.engine import Engine

from platform_db.models import IncidentRecord, utc_now
from platform_db.session import session_scope


def record_incident_record(
    engine: Engine,
    *,
    scenario: str,
    status: str,
    duration_ms: float,
    diagnosis: dict[str, Any] | None = None,
    model: str | None = None,
    error_type: str | None = None,
    trace_id: str | None = None,
) -> str:
    """Persist one successful or failed investigation in the platform database."""
    payload = diagnosis or {}
    record_id = uuid.uuid4().hex
    with session_scope(engine) as session:
        session.add(
            IncidentRecord(
                id=record_id,
                scenario=scenario[:256],
                status=status,
                severity=payload.get("severity"),
                incident_summary=payload.get("incident_summary"),
                root_cause=payload.get("root_cause"),
                evidence=payload.get("evidence") or [],
                confidence=payload.get("confidence"),
                proposed_fix=payload.get("proposed_fix"),
                model=model,
                duration_ms=max(0.0, float(duration_ms)),
                error_type=error_type,
                trace_id=trace_id,
                created_at=utc_now(),
            )
        )
    return record_id
