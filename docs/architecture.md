# Enterprise AI Agent Platform Architecture

## Overview

The repository has evolved from a standalone incident-investigation agent into a modular set of shared services for AI applications and agents. The platform provides centralized model access, persistence and retrieval, evaluation workflows, and observability foundations. **AgentShield** is the reference LangGraph agent used to exercise these capabilities.

The project is a reference implementation and development platform; it is not yet a fully managed multi-tenant agent-hosting service.

## High-level architecture

```mermaid
flowchart TD
    User["User / External AI Application"] --> API["AgentShield FastAPI / Dashboard"]
    External["External Agent"] --> Gateway["LLM Gateway API"]
    API --> Agent["AgentShield LangGraph Workflow"]
    Agent --> MCP["Read-only MCP Diagnostics"]
    Agent --> RAG["RAG Service"]
    Agent --> Gateway
    Gateway --> Policy["Virtual Key, Model Allowlist, Rate and Budget Checks"]
    Policy --> Gemini["Google Gemini"]
    Policy --> Ollama["Ollama (Optional)"]
    Gateway --> PG["Platform Database: PostgreSQL + pgvector"]
    RAG --> PG
    API --> SimDB["Incident Simulator SQLite"]
    API --> PG
    Agent --> OTEL["OpenTelemetry"]
    Gateway --> OTEL
    OTEL --> Collector["OTel Collector"]
    Collector --> Jaeger["Jaeger"]
    Collector --> Metrics["Prometheus / Metrics"]
    Metrics --> Grafana["Grafana"]
    Eval["Evaluation Pipeline"] --> Agent
```

The standalone gateway is available to external clients over HTTP. AgentShield can call it when both `AGENTSHIELD_GATEWAY_URL` and `AGENTSHIELD_GATEWAY_KEY` are configured; otherwise, the API process uses an embedded `GatewayService` backed by the platform database.

## Component responsibilities

| Component | Module | Responsibility |
|---|---|---|
| **LLM Gateway** | `gateway/` | LiteLLM provider abstraction, virtual API keys, model allowlists, rate limits, token/spend budgets, retries, fallback, usage, and audit records. |
| **Platform persistence** | `platform_db/` | SQLAlchemy models, connection pooling, Alembic migrations, PostgreSQL + pgvector, and SQLite fallback for local development. |
| **RAG pipeline** | `rag/` | Document normalization, SHA-256 deduplication, chunking, deterministic feature-hashed embeddings, and category-filtered similarity retrieval. |
| **AgentShield agent** | `app/agent.py` | LangGraph investigation flow: gather evidence, retrieve runbooks, analyze evidence, and return a structured diagnosis. |
| **MCP diagnostics** | `app/mcp_server.py` | Four read-only tools for application logs, metrics, database health, and deployment history. |
| **Observability** | `telemetry/`, `monitoring/` | OpenTelemetry instrumentation and trace context, Prometheus metrics, alert rules, Grafana dashboards, and Jaeger configuration. |
| **Evaluation** | `evaluation/platform_eval.py` | 15-case dataset with deterministic replay and optional live-model evaluation. |
| **Operations UI** | `dashboard/streamlit_app.py` | Streamlit incident investigation and platform operations dashboard. |

## AgentShield investigation lifecycle

1. A user or operator submits an investigation through `POST /api/investigate`.
2. LangGraph's evidence-gathering step invokes the four allowlisted read-only MCP tools over stdio.
3. Diagnostic output is validated, bounded, and sanitized before it is added to the model context as untrusted evidence.
4. The retrieval step queries the RAG service for relevant operational runbooks. Runbook context is kept separate from raw diagnostic evidence.
5. The analysis step calls the centralized gateway integration and validates the model response against the structured diagnosis schema.
6. Investigation metrics and incident records are persisted; gateway usage, audit events, and telemetry are recorded where configured.

The current simulator is built around predefined failure scenarios. It does not connect to arbitrary customer infrastructure or prove that it can diagnose every possible production outage.

## Gateway request lifecycle

1. An agent sends `POST /v1/chat/completions` with a scoped virtual API key.
2. The gateway validates key hash, expiry, revocation status, model allowlist, request rate, and configured token/spend budgets.
3. LiteLLM routes the request to the configured provider.
4. The gateway applies configured retries and can attempt the configured Ollama fallback when enabled and available.
5. Usage, estimated cost, audit events, metrics, and trace context are recorded.

Administrative key-management endpoints are separate from agent inference endpoints and require `GATEWAY_ADMIN_TOKEN`.

## Data boundaries

- **Incident simulator state:** SQLite, configured by `AGENTSHIELD_DB_PATH`.
- **Platform data:** PostgreSQL + pgvector when `PLATFORM_DATABASE_URL` is configured; local SQLite fallback otherwise.
- **Platform schema:** PostgreSQL tables are isolated under `agentshield_platform`; pgvector extension is installed in `public`.
- **RAG documents:** stored as document metadata, chunks, and vector representations in the platform database.

The simulator database and platform database are separate concerns even when both use SQLite in a lightweight local setup.

## Evaluation and operational visibility

- Deterministic evaluation replays 15 incident cases and checks the configured pipeline rubric without requiring live model inference.
- Live evaluation calls the configured model provider and measures output-related quality and operational metrics.
- OpenTelemetry, Prometheus, Grafana, and Jaeger configurations are included in the repository and Compose stack. Verify actual trace continuity and dashboard data in a running environment before treating them as operationally validated.

## Current boundaries

- RAG uses a deterministic feature-hashed embedder, not a pretrained semantic embedding model.
- The incident application is a simulator with predefined scenarios, not an arbitrary production observability integration.
- The Render Blueprints deploy the API, dashboard and gateway. The full Compose observability stack is local.
- Render's configured simulator database path is ephemeral, and remediation is disabled in the hosted demo.
- Terraform checks validate infrastructure definitions; they do not provision cloud resources by themselves.

See the [documentation index](README.md) for API, configuration, deployment, operations, security, evaluation, and observability guides.
