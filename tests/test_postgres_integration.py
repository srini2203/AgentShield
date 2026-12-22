"""PostgreSQL integration checks for schema isolation and pgvector-backed retrieval."""

import os

import pytest
from sqlalchemy import select, text

from platform_db.session import check_platform_db_health, init_platform_db
from rag.service import RagService
from platform_db.models import IncidentRecord
from platform_db.repository import record_incident_record
from platform_db.session import session_scope


def test_postgres_schema_migrations_and_pgvector_retrieval() -> None:
    """Verify CI PostgreSQL uses the isolated schema and native pgvector type."""
    database_url = os.environ.get("PLATFORM_DATABASE_URL", "")
    if not database_url.startswith("postgresql"):
        pytest.skip("PostgreSQL integration test requires PLATFORM_DATABASE_URL.")

    engine = init_platform_db()
    health = check_platform_db_health(engine)

    assert health["connected"] is True
    assert health["dialect"] == "postgresql"
    assert health["schema"] == "agentshield_platform"
    assert health["pgvector_enabled"] is True

    with engine.connect() as connection:
        extension_schema = connection.execute(
            text(
                "SELECT namespace.nspname "
                "FROM pg_extension extension "
                "JOIN pg_namespace namespace ON namespace.oid = extension.extnamespace "
                "WHERE extension.extname = 'vector'"
            )
        ).scalar_one()
        embedding_type = connection.execute(
            text(
                "SELECT udt_name FROM information_schema.columns "
                "WHERE table_schema = 'agentshield_platform' "
                "AND table_name = 'rag_chunks' AND column_name = 'embedding'"
            )
        ).scalar_one()

    assert extension_schema == "public"
    assert embedding_type == "vector"

    rag = RagService(engine)
    rag.ingest_document(
        source_uri="ci/postgres-vector-runbook.md",
        title="PostgreSQL vector integration runbook",
        category="database",
        content="PostgreSQL connection pool exhaustion and vector retrieval troubleshooting.",
    )
    hits = rag.retrieve(
        "PostgreSQL connection pool exhaustion",
        category="database",
        top_k=1,
        actor="ci_postgres_test",
    )
    assert len(hits) == 1
    assert hits[0]["title"] == "PostgreSQL vector integration runbook"

    record_id = record_incident_record(
        engine,
        scenario="database_failure",
        status="success",
        duration_ms=42.5,
        diagnosis={
            "severity": "HIGH",
            "incident_summary": "Database connection pool exhausted",
            "root_cause": "Pool capacity exhausted",
            "evidence": ["Connection pool usage reached its limit"],
            "confidence": 0.95,
            "proposed_fix": "Increase pool capacity after review",
        },
        model="gemini-test",
        trace_id="1" * 32,
    )
    with session_scope(engine) as session:
        persisted = session.execute(
            select(IncidentRecord).where(IncidentRecord.id == record_id)
        ).scalar_one()
        assert persisted.scenario == "database_failure"
        assert persisted.severity == "HIGH"
        assert persisted.status == "success"
        assert persisted.trace_id == "1" * 32
    engine.dispose()
