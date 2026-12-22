"""Virtual API key issuance, hashing, rate limiting, and budget enforcement."""

from __future__ import annotations

from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
import hashlib
import secrets
import threading
import time
from typing import Any, Optional
import uuid

from sqlalchemy import Engine, select

from platform_db.models import AuditEvent, VirtualApiKey
from platform_db.session import session_scope


class GatewayAuthError(Exception):
    """Raised when virtual key authentication or authorization fails."""

    def __init__(self, message: str, status_code: int = 401, reason: str = "unauthorized"):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.reason = reason


def hash_virtual_key(raw_key: str) -> str:
    """Return SHA-256 hex digest of a virtual API key."""
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


class SlidingWindowRateLimiter:
    """Thread-safe 60-second sliding-window RPM rate limiter per virtual key."""

    def __init__(self, window_seconds: float = 60.0) -> None:
        self._window = window_seconds
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check_and_record(self, key_id: str, limit_rpm: int) -> bool:
        """Return True if request is within limit and record it; False if rate-limited."""
        if limit_rpm <= 0:
            return False
        now = time.monotonic()
        cutoff = now - self._window
        with self._lock:
            bucket = self._buckets[key_id]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= limit_rpm:
                return False
            bucket.append(now)
            return True


def record_audit_event(
    engine: Engine,
    *,
    actor: str,
    event_type: str,
    resource: str,
    action: str,
    decision: str,
    details: Optional[dict[str, Any]] = None,
    trace_id: Optional[str] = None,
) -> None:
    """Persist a structured audit event without storing secrets."""
    with session_scope(engine) as session:
        session.add(
            AuditEvent(
                actor=actor,
                event_type=event_type,
                resource=resource,
                action=action,
                decision=decision,
                details=details or {},
                trace_id=trace_id,
            )
        )


def issue_virtual_key(
    engine: Engine,
    *,
    name: str,
    agent_id: str,
    allowed_models: list[str],
    rate_limit_rpm: int = 60,
    token_budget: Optional[int] = None,
    spend_budget_usd: Optional[float] = None,
    expires_in_days: Optional[int] = None,
    actor: str = "admin",
) -> tuple[dict[str, Any], str]:
    """Create a new scoped virtual API key and return (metadata_dict, raw_secret)."""
    raw_secret = f"agsh_{secrets.token_urlsafe(24)}"
    key_id = f"key_{uuid.uuid4().hex[:12]}"
    key_prefix = raw_secret[:12]
    key_hash = hash_virtual_key(raw_secret)
    expires_at = (
        datetime.now(timezone.utc) + timedelta(days=expires_in_days)
        if expires_in_days is not None
        else None
    )

    with session_scope(engine) as session:
        record = VirtualApiKey(
            id=key_id,
            name=name,
            key_prefix=key_prefix,
            key_hash=key_hash,
            agent_id=agent_id,
            allowed_models=list(allowed_models),
            rate_limit_rpm=rate_limit_rpm,
            token_budget=token_budget,
            spend_budget_usd=spend_budget_usd,
            expires_at=expires_at,
        )
        session.add(record)

    record_audit_event(
        engine,
        actor=actor,
        event_type="virtual_key_issued",
        resource=key_id,
        action="create",
        decision="allowed",
        details={"agent_id": agent_id, "allowed_models": allowed_models, "rate_limit_rpm": rate_limit_rpm},
    )

    return (
        {
            "id": key_id,
            "name": name,
            "key_prefix": key_prefix,
            "agent_id": agent_id,
            "allowed_models": list(allowed_models),
            "rate_limit_rpm": rate_limit_rpm,
            "token_budget": token_budget,
            "spend_budget_usd": spend_budget_usd,
            "expires_at": expires_at.isoformat() if expires_at else None,
            "revoked": False,
        },
        raw_secret,
    )


def revoke_virtual_key(engine: Engine, key_id: str, actor: str = "admin") -> bool:
    """Revoke a virtual API key by ID."""
    with session_scope(engine) as session:
        record = session.get(VirtualApiKey, key_id)
        if record is None:
            return False
        record.revoked = True

    record_audit_event(
        engine,
        actor=actor,
        event_type="virtual_key_revoked",
        resource=key_id,
        action="revoke",
        decision="allowed",
    )
    return True


def list_virtual_keys(engine: Engine) -> list[dict[str, Any]]:
    """Return metadata for all virtual keys (never exposing hashes or secrets)."""
    with session_scope(engine) as session:
        rows = session.scalars(select(VirtualApiKey).order_by(VirtualApiKey.created_at.desc())).all()
        return [
            {
                "id": r.id,
                "name": r.name,
                "key_prefix": r.key_prefix,
                "agent_id": r.agent_id,
                "allowed_models": r.allowed_models,
                "rate_limit_rpm": r.rate_limit_rpm,
                "token_budget": r.token_budget,
                "spend_budget_usd": r.spend_budget_usd,
                "tokens_used": r.tokens_used,
                "spend_usd": round(r.spend_usd, 6),
                "expires_at": r.expires_at.isoformat() if r.expires_at else None,
                "revoked": r.revoked,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]


def authorize_virtual_key(
    engine: Engine,
    rate_limiter: SlidingWindowRateLimiter,
    raw_key: Optional[str],
    requested_model: Optional[str] = None,
    trace_id: Optional[str] = None,
) -> VirtualApiKey:
    """Validate virtual key, model access, rate limit, and token/spend budgets."""
    if not raw_key:
        raise GatewayAuthError("Missing virtual API key.", status_code=401, reason="missing_key")

    digest = hash_virtual_key(raw_key)
    with session_scope(engine) as session:
        key_obj = session.scalar(select(VirtualApiKey).where(VirtualApiKey.key_hash == digest))
        if key_obj is None:
            record_audit_event(
                engine,
                actor="unknown",
                event_type="gateway_auth",
                resource=requested_model or "gateway",
                action="inference",
                decision="denied",
                details={"reason": "invalid_key"},
                trace_id=trace_id,
            )
            raise GatewayAuthError("Invalid virtual API key.", status_code=401, reason="invalid_key")

        if key_obj.revoked:
            record_audit_event(
                engine,
                actor=key_obj.agent_id,
                event_type="gateway_auth",
                resource=requested_model or "gateway",
                action="inference",
                decision="denied",
                details={"reason": "revoked", "key_id": key_obj.id},
                trace_id=trace_id,
            )
            raise GatewayAuthError("Virtual API key has been revoked.", status_code=403, reason="revoked")

        if key_obj.expires_at is not None:
            exp = key_obj.expires_at
            if exp.tzinfo is None:
                exp = exp.replace(tzinfo=timezone.utc)
            if exp <= datetime.now(timezone.utc):
                record_audit_event(
                    engine,
                    actor=key_obj.agent_id,
                    event_type="gateway_auth",
                    resource=requested_model or "gateway",
                    action="inference",
                    decision="denied",
                    details={"reason": "expired", "key_id": key_obj.id},
                    trace_id=trace_id,
                )
                raise GatewayAuthError("Virtual API key has expired.", status_code=403, reason="expired")

        if requested_model and key_obj.allowed_models and requested_model not in key_obj.allowed_models:
            record_audit_event(
                engine,
                actor=key_obj.agent_id,
                event_type="gateway_authz",
                resource=requested_model,
                action="inference",
                decision="denied",
                details={"reason": "model_not_allowed", "allowed_models": key_obj.allowed_models},
                trace_id=trace_id,
            )
            raise GatewayAuthError(
                f"Model '{requested_model}' is not permitted for this virtual key.",
                status_code=403,
                reason="model_not_allowed",
            )

        if not rate_limiter.check_and_record(key_obj.id, key_obj.rate_limit_rpm):
            record_audit_event(
                engine,
                actor=key_obj.agent_id,
                event_type="gateway_rate_limit",
                resource=requested_model or "gateway",
                action="inference",
                decision="denied",
                details={"reason": "rate_limit_exceeded", "limit_rpm": key_obj.rate_limit_rpm},
                trace_id=trace_id,
            )
            raise GatewayAuthError(
                f"Rate limit exceeded ({key_obj.rate_limit_rpm} RPM).",
                status_code=429,
                reason="rate_limit_exceeded",
            )

        if key_obj.token_budget is not None and key_obj.tokens_used >= key_obj.token_budget:
            record_audit_event(
                engine,
                actor=key_obj.agent_id,
                event_type="gateway_budget",
                resource=requested_model or "gateway",
                action="inference",
                decision="denied",
                details={"reason": "token_budget_exceeded", "token_budget": key_obj.token_budget},
                trace_id=trace_id,
            )
            raise GatewayAuthError(
                "Token budget exhausted for virtual key.",
                status_code=429,
                reason="token_budget_exceeded",
            )

        if key_obj.spend_budget_usd is not None and key_obj.spend_usd >= key_obj.spend_budget_usd:
            record_audit_event(
                engine,
                actor=key_obj.agent_id,
                event_type="gateway_budget",
                resource=requested_model or "gateway",
                action="inference",
                decision="denied",
                details={"reason": "spend_budget_exceeded", "spend_budget_usd": key_obj.spend_budget_usd},
                trace_id=trace_id,
            )
            raise GatewayAuthError(
                "Spend budget exhausted for virtual key.",
                status_code=429,
                reason="spend_budget_exceeded",
            )

        session.expunge(key_obj)
        return key_obj
