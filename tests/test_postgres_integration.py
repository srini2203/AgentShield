"""PostgreSQL integration checks for schema isolation and pgvector-backed retrieval."""

import os

import pytest
from sqlalchemy import text

from platform_db.session import check_platform_db_health, init_platform_db
from rag.service import RagService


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
    engine.dispose()
