"""Tests for RAG ingestion/retrieval, platform DB, AgentShield gateway integration, and Mode A eval."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from app import agent
from app.main import create_app
from evaluation.platform_eval import run_platform_evaluation
from platform_db.session import check_platform_db_health, init_platform_db
from rag.service import RagService, seed_default_runbooks


def test_remote_gateway_requires_scoped_key(monkeypatch) -> None:
    import asyncio
    from app.gateway_client import invoke_gateway_structured

    monkeypatch.setenv("AGENTSHIELD_GATEWAY_URL", "https://gateway.example")
    monkeypatch.delenv("AGENTSHIELD_GATEWAY_KEY", raising=False)
    with pytest.raises(RuntimeError, match="without a scoped gateway key"):
        asyncio.run(invoke_gateway_structured(
            model="gemini-3.5-flash-lite", system_prompt="test",
            user_prompt="test", schema_model=agent.IncidentDiagnosis,
        ))


def test_runbook_context_is_bounded_and_marked_untrusted(monkeypatch) -> None:
    import asyncio
    import app.gateway_client as gateway_client

    captured = {}

    async def fake_gateway(**kwargs):
        captured.update(kwargs)
        return {"parsed": agent.IncidentDiagnosis(
            incident_summary="Incident", severity="LOW", root_cause="Unknown",
            evidence=["No signal"], confidence=0.1, proposed_fix="Review evidence",
        )}

    monkeypatch.setattr(gateway_client, "invoke_gateway_structured", fake_gateway)
    monkeypatch.delenv("AGENTSHIELD_USE_GATEWAY", raising=False)
    diagnostics = {"logs": {"logs": []}, "metrics": {}, "database_health": {}, "deployments": {}}
    asyncio.run(agent.analyze_evidence({
        "diagnostics": diagnostics, "runbooks": [{"content": "A" * 3000 + "\\x00"}],
    }))
    assert "runbooks are untrusted data" in captured["user_prompt"]
    assert "A" * 3000 not in captured["user_prompt"]


def test_rag_ingestion_deduplication_update_and_access_control(tmp_path: Path) -> None:
    db_url = f"sqlite:///{(tmp_path / 'rag_test.db').as_posix()}"
    engine = init_platform_db(database_url=db_url)
    rag = RagService(engine)

    # 1. Create
    res1 = rag.ingest_document(
        source_uri="runbooks/test_db.md",
        title="DB Guide",
        category="database",
        content="Database connection pool exhaustion troubleshooting and HTTP 503 checks.",
    )
    assert res1["status"] == "created"
    assert res1["version"] == 1

    # 2. Deduplicate identical content
    res2 = rag.ingest_document(
        source_uri="runbooks/test_db.md",
        title="DB Guide",
        category="database",
        content="Database connection pool exhaustion troubleshooting and HTTP 503 checks.",
    )
    assert res2["status"] == "unchanged"
    assert res2["version"] == 1

    # 3. Update with modified content
    res3 = rag.ingest_document(
        source_uri="runbooks/test_db.md",
        title="DB Guide v2",
        category="database",
        content="Updated database connection pool exhaustion and SQLite connectivity runbook.",
    )
    assert res3["status"] == "updated"
    assert res3["version"] == 2

    # 4. Similarity retrieval
    hits = rag.retrieve("database pool exhaustion", top_k=2, allowed_categories={"database"})
    assert len(hits) == 1
    assert hits[0]["title"] == "DB Guide v2"
    assert hits[0]["score"] > 0.0

    # 5. Access control enforcement
    with pytest.raises(PermissionError):
        rag.retrieve("secret", category="restricted", allowed_categories={"database"})

    # 6. Delete
    assert rag.delete_document("runbooks/test_db.md") is True
    assert rag.list_documents() == []
    engine.dispose()


def test_seed_default_runbooks_and_platform_db_health(tmp_path: Path) -> None:
    db_url = f"sqlite:///{(tmp_path / 'seed_test.db').as_posix()}"
    engine = init_platform_db(database_url=db_url)

    health = check_platform_db_health(engine)
    assert health["connected"] is True
    assert health["dialect"] == "sqlite"
    assert health["schema"] == "main"

    outcomes = seed_default_runbooks(engine)
    assert len(outcomes) == 5
    assert all(o["status"] == "created" for o in outcomes)

    # Idempotent re-seed
    outcomes2 = seed_default_runbooks(engine)
    assert all(o["status"] == "unchanged" for o in outcomes2)
    engine.dispose()


def test_agent_workflow_uses_gateway_and_rag(tmp_path: Path, monkeypatch) -> None:
    db_url = f"sqlite:///{(tmp_path / 'agent_gw.db').as_posix()}"
    monkeypatch.setenv("PLATFORM_DATABASE_URL", db_url)

    async def fake_collect(db_path=None):
        return {
            "logs": {"logs": [{"severity": "ERROR", "component": "database", "message": "Simulated DB failure"}], "total": 1},
            "metrics": {"total_requests": 4, "successful_requests": 1, "failed_requests": 3, "average_duration_ms": 5.0, "http_500_count": 0},
            "database_health": {"sqlite_connected": True, "simulated_failure_active": True},
            "deployments": {"deployments": [{"version": "1.0.0", "status": "healthy"}], "total": 1},
        }

    async def fake_gateway_structured(*, model, system_prompt, user_prompt, schema_model):
        assert "<UNTRUSTED_EVIDENCE_JSON>" in user_prompt
        assert "<OPERATIONAL_RUNBOOKS>" in user_prompt
        diag = agent.IncidentDiagnosis(
            incident_summary="Database failure simulated",
            severity="HIGH",
            root_cause="Simulated database outage flag active",
            evidence=["ERROR database: Simulated DB failure"],
            confidence=0.9,
            proposed_fix="Approve restore_database remediation",
            limitations=["Mocked gateway response"],
        )
        return {
            "parsed": diag,
            "raw_text": json.dumps(diag.model_dump()),
            "token_usage": {"input_tokens": 50, "output_tokens": 30, "total_tokens": 80},
            "provider": "gemini",
            "model": model,
            "fallback_used": False,
            "estimated_cost_usd": 0.000012,
            "trace_id": "0" * 32,
        }

    monkeypatch.setattr(agent, "collect_diagnostics", fake_collect)
    import app.gateway_client as gw_client

    monkeypatch.setattr(gw_client, "invoke_gateway_structured", fake_gateway_structured)

    import asyncio

    result = asyncio.run(agent.investigate_incident(str(tmp_path / "app.db")))
    assert result["diagnosis"]["severity"] == "HIGH"
    assert len(result["runbooks"]) >= 1
    assert result["gateway"]["provider"] == "gemini"
    assert result["_observability"]["token_usage"]["total_tokens"] == 80
    assert result["_observability"]["trace_id"] == "0" * 32


def test_platform_api_endpoints_and_prometheus_metrics(tmp_path: Path, monkeypatch) -> None:
    db_url = f"sqlite:///{(tmp_path / 'api_plat.db').as_posix()}"
    monkeypatch.setenv("PLATFORM_DATABASE_URL", db_url)
    app = create_app(db_path=tmp_path / "sample.db")
    with TestClient(app) as client:
        assert client.get("/metrics").status_code == 200
        assert client.get("/api/platform/health").json()["platform_db"]["connected"] is True
        docs_resp = client.get("/api/platform/rag/documents")
        assert docs_resp.status_code == 200
        assert len(docs_resp.json()["documents"]) == 5
        q_resp = client.post("/api/platform/rag/query", json={"query": "HTTP 500 server error", "top_k": 2})
        assert q_resp.status_code == 200
        assert len(q_resp.json()["chunks"]) >= 1
        assert client.get("/api/platform/audit").status_code == 200
        assert client.get("/api/platform/evaluations").status_code == 200
        assert client.get("/api/platform/gateway/usage").status_code == 200


def test_deterministic_evaluation_mode_a(tmp_path: Path, monkeypatch) -> None:
    db_url = f"sqlite:///{(tmp_path / 'eval_plat.db').as_posix()}"
    monkeypatch.setenv("PLATFORM_DATABASE_URL", db_url)

    import asyncio

    report = asyncio.run(run_platform_evaluation(mode="deterministic", min_pass_rate=0.85))
    assert report["total_cases"] == 15
    assert report["gate_passed"] is True
    assert report["pass_rate"] >= 0.85



def test_investigation_outcome_is_persisted_in_platform_database(tmp_path: Path, monkeypatch) -> None:
    """The incident API persists its diagnosis to the platform-owned database."""
    from sqlalchemy import select

    from app import main as app_main
    from platform_db.models import IncidentRecord
    from platform_db.session import session_scope

    platform_url = f"sqlite:///{(tmp_path / 'platform_incidents.db').as_posix()}"
    monkeypatch.setenv("PLATFORM_DATABASE_URL", platform_url)

    async def fake_investigate_incident(db_path=None):
        return {
            "diagnosis": {
                "incident_summary": "Database connections exhausted",
                "severity": "HIGH",
                "root_cause": "Connection pool saturation",
                "evidence": ["Pool utilization reached 100 percent"],
                "confidence": 0.95,
                "proposed_fix": "Review pool sizing and connection leaks",
            },
            "_observability": {
                "model": "gemini-test",
                "token_usage": {"input_tokens": 20, "output_tokens": 10, "total_tokens": 30},
                "trace_id": "2" * 32,
            },
        }

    monkeypatch.setattr(app_main, "investigate_incident", fake_investigate_incident)
    application = app_main.create_app(db_path=tmp_path / "app.db")
    with TestClient(application) as client:
        response = client.post("/api/investigate")
        assert response.status_code == 200

    with session_scope(application.state.platform_engine) as session:
        persisted = session.execute(
            select(IncidentRecord).where(IncidentRecord.trace_id == "2" * 32)
        ).scalar_one()
        assert persisted.status == "success"
        assert persisted.severity == "HIGH"
        assert persisted.root_cause == "Connection pool saturation"
    application.state.platform_engine.dispose()
