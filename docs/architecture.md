# AgentShield AI Platform Architecture

## Overview

AgentShield has evolved from a standalone incident-investigation agent into a modular, production-oriented AI platform capable of hosting, securing, evaluating, monitoring, and operating multiple AI agents.

```mermaid
flowchart TD
    User["User / External Agent"] --> Auth["Platform API & Virtual Key Auth"]
    Auth --> Gateway["LLM Gateway (LiteLLM + FastAPI)"]
    Gateway --> Gemini["Google Gemini (Primary)"]
    Gateway --> Ollama["Ollama (Optional Local Fallback)"]
    Gateway --> Agent["AgentShield LangGraph Workflow"]
    Agent --> MCP["MCP Diagnostic Tools (Read-Only)"]
    Agent --> RAG["RAG Retrieval Service"]
    Agent --> Eval["Evaluation Framework (Mode A & Mode B)"]
    Gateway --> PG["PostgreSQL + pgvector (SQLite Local Fallback)"]
    Agent --> PG
    RAG --> PG
    Eval --> PG
```

## Component Responsibilities

| Component | Module | Responsibility |
|---|---|---|
| **LLM Gateway** | `gateway/` | Centralized LiteLLM routing, virtual API keys, rate limits, budgets, retries, provider fallback, and cost accounting. |
| **Platform Persistence** | `platform_db/` | SQLAlchemy ORM, connection pooling, Alembic migrations, PostgreSQL + `pgvector` (with SQLite local fallback). |
| **RAG Pipeline** | `rag/` | Document ingestion, SHA-256 deduplication, chunking, embeddings, and access-controlled similarity search. |
| **AgentShield Agent** | `app/agent.py` | 3-node LangGraph workflow (`gather_evidence` -> `retrieve_runbooks` -> `analyze_evidence`), MCP read-only tools, and structured `IncidentDiagnosis`. |
| **Observability** | `telemetry/`, `monitoring/` | OpenTelemetry trace propagation (`traceparent`), Prometheus metrics (`/metrics`), alert rules, and Grafana dashboards. |
| **Evaluation & Gates** | `evaluation/platform_eval.py` | 15-scenario dataset with Mode A (deterministic CI replay) and Mode B (live model evaluation). |
| **Operations UI** | `dashboard/streamlit_app.py` | SOC dashboard with separated operational monitoring and administrative key management. |

## Request Lifecycle

1. **AgentShield Investigation (`POST /api/investigate`)**:
   - LangGraph `gather_evidence` invokes the 4 read-only MCP diagnostic tools over `stdio` and validates/sanitizes evidence.
   - LangGraph `retrieve_runbooks` queries `RagService` for relevant operational runbooks (strictly separated from untrusted logs).
   - LangGraph `analyze_evidence` calls `invoke_gateway_structured()` using AgentShield's scoped virtual API key (`agentshield-investigator`).
   - The LLM Gateway authenticates the key, checks model allowlist, sliding-window RPM rate limit, and token/spend budgets, then routes to Gemini (with retry + optional Ollama fallback).
   - Usage, cost, audit events, Prometheus metrics, and OpenTelemetry spans are recorded without logging raw prompts or credentials.
2. **External Agent Integration**:
   - Any external agent can be issued a scoped virtual key via `POST /admin/keys` and immediately consume `POST /v1/chat/completions`, `RagService`, and `telemetry` without rebuilding gateway, storage, or observability infrastructure.
