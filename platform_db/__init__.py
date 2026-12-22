"""PostgreSQL + pgvector (with SQLite local fallback) persistence layer for AgentShield Platform."""

from platform_db.models import (
    AuditEvent,
    Base,
    EvaluationRun,
    GatewayUsageRecord,
    RagChunk,
    RagDocument,
    VirtualApiKey,
)
from platform_db.session import (
    check_platform_db_health,
    create_platform_engine,
    get_session_factory,
    init_platform_db,
    resolve_platform_database_url,
    session_scope,
)

__all__ = [
    "AuditEvent",
    "Base",
    "EvaluationRun",
    "GatewayUsageRecord",
    "RagChunk",
    "RagDocument",
    "VirtualApiKey",
    "check_platform_db_health",
    "create_platform_engine",
    "get_session_factory",
    "init_platform_db",
    "resolve_platform_database_url",
    "session_scope",
]
