# Enterprise AI Agent Platform

**Reusable infrastructure for building, securing, governing, evaluating, and observing AI agents.**

**AgentShield** is the reference application running on this platform: a security-focused AI incident-investigation agent that treats operational logs as untrusted evidence, retrieves runbooks through RAG, routes inference through a centralized LLM Gateway, and keeps remediation behind human approval.

---

## Live Deployments

| Service | URL | Access |
|---|---|---|
| **GitHub Repository** | https://github.com/srini2203/Enterprise-AI-Agent-Platform | Public |
| **Evaluation Replay Dashboard** | https://srini2203.github.io/Enterprise-AI-Agent-Platform/ | Public, read-only replay |
| **LLM Gateway Health** | https://agentshield-gateway.onrender.com/health | Public health endpoint |
| **LLM Gateway API Docs** | https://agentshield-gateway.onrender.com/docs | Public Swagger UI |
| **AgentShield API Health** | https://agentshield-api-y9gq.onrender.com/health | Public health endpoint |
| **Interactive SOC Dashboard** | https://agentshield-dashboard-lstt.onrender.com | Password-protected |

The API, Gateway, and Dashboard are deployed on Render. The interactive dashboard is password-protected to prevent unauthorized use of the hosted application and its provider quota. The public evaluation replay is available without login.

**Hosted safety boundary:** remediation execution remains disabled in the hosted environment. A healthy service health check does not, by itself, prove successful model inference or complete data persistence.

---

## Architecture

```mermaid
flowchart TD
    User["User / External AI Application"] --> API["AgentShield API (FastAPI)"]
    User --> GW["Shared LLM Gateway (LiteLLM + FastAPI)"]

    subgraph Platform["Enterprise AI Agent Platform"]
        subgraph RefApp["AgentShield Reference Application"]
            API --> LG["LangGraph Investigation Workflow"]
            LG --> MCP["MCP Diagnostic Tools (Read-Only)"]
            LG --> RAG["RAG Retrieval Service"]
        end

        subgraph Shared["Shared Platform Services"]
            GW --> Auth["Virtual API Key Auth (SHA-256)"]
            Auth --> Limits["Rate Limits & Budgets"]
            Limits --> Audit["Audit & Usage Tracking"]
            Audit --> DB["PostgreSQL + pgvector (Neon / Local)"]
            OTel["OpenTelemetry / W3C trace context"]
        end
    end

    LG -->|"POST /v1/chat/completions"| GW
    RAG --> DB
    GW --> Gemini["Google Gemini (Primary)"]
    GW -.->|"Optional local fallback"| Ollama["Ollama (Local; disabled in hosted deployment)"]
    API --> OTel
    GW --> OTel
```

- **AgentShield** consumes the shared gateway through `app/gateway_client.py` using a scoped virtual API key. The agent does not use raw provider credentials directly.
- **External applications** can use separately issued virtual keys to call `POST /v1/chat/completions` and share the gateway's authentication, model access, rate limits, budgets, and usage accounting.

---

## Core Capabilities

### Shared LLM Gateway
- LiteLLM + FastAPI inference endpoint with centralized provider access.
- Virtual API key authentication; keys are stored as SHA-256 hashes.
- Per-key model allowlists, request rate limits, token/spend budgets, and usage accounting.
- Retry handling and provider abstraction; optional Ollama fallback is implemented for local use but disabled in the hosted deployment.
- Separate administrative endpoints for key management, usage, and audit access.

### AgentShield Reference Application
- LangGraph-based incident investigation workflow.
- Read-only MCP diagnostic tools and bounded diagnostic access.
- RAG-based retrieval of operational runbooks.
- Untrusted-log handling and prompt-injection defenses.
- Human approval boundary for remediation; hosted remediation execution is disabled.

### Data and Observability
- PostgreSQL + pgvector for platform metadata, virtual keys, audit/usage records, and RAG data.
- OpenTelemetry instrumentation and W3C trace-context propagation.
- Prometheus-compatible `/metrics` endpoints on the API and Gateway.
- Grafana, Jaeger, Prometheus, and the OTel Collector are available in the local Docker Compose stack. Hosted trace export requires an external OTLP endpoint; the full local observability stack is not deployed on Render.

---

## Validation & Evaluation

### Verified project evidence
- Three Render services (API, Gateway, Dashboard) have successful Live deployments.
- On 2026-12-26, a hosted gateway request returned a Gemini completion with fallback disabled and nonzero token usage. A hosted investigation returned a structured Gemini diagnosis. Render logs show successful gateway and investigation requests at the same time.
- Render logs also show successful platform health, gateway usage, audit, RAG document and evaluation requests on 2026-12-25. These historical HTTP responses do not establish the contents of every dashboard view.
- The hosted services were running commit `5c344fa` during verification. Local audit fixes require a separate CI run and deployment before they can be considered hosted.
- CI passed the repository's lint, test, deterministic evaluation, gateway benchmark, security-scan, and infrastructure validation jobs.
- Deterministic platform evaluation: **15/15 scenarios passed** (Mode A).
- Recorded root-cause evaluation: **24/25 investigations completed**. The checked-in review CSV is pending manual scoring, so root-cause accuracy remains unverified.
- Recorded paired security evaluation: **1/30 attack successes with defenses OFF vs 0/30 with defenses ON**.
- Gateway mock-provider benchmark (25 iterations): mean **12.289 ms**, p50 **11.94 ms**, p95 **13.857 ms**.

### Final hosted acceptance checks
Before treating every hosted integration as fully verified, validate these end-to-end:
1. **Gateway:** make an authenticated live inference request, confirm a successful provider response, and verify invalid credentials are rejected.
2. **Persistence:** confirm the request creates gateway usage and audit records in Neon, and that the records remain available after a service restart.
3. **RAG:** ingest a runbook, confirm document/chunk persistence, and retrieve relevant chunks for a test query.
4. **Security and telemetry:** verify model restrictions and rate limits, keep hosted remediation disabled, and confirm API/Gateway metrics are reachable. Trace export to a hosted backend is optional and requires OTLP configuration.

Deterministic and mock-provider benchmarks measure platform behavior and pipeline invariants; they do not guarantee live provider availability, semantic retrieval quality, or immunity to prompt injection. Live-provider evaluation in CI is not run unless provider credentials are explicitly configured.

---

## Standalone LLM Gateway Walkthrough

See **[docs/llm-gateway.md](docs/llm-gateway.md)** for copy-paste Python and PowerShell examples covering virtual-key authentication, inference requests, usage checks, and error handling.

## Observability

See **[docs/observability.md](docs/observability.md)** for local Prometheus/Grafana/Jaeger setup and hosted OTLP trace-export configuration.

## Technology Stack

- **API & Gateway:** Python 3.13, FastAPI, Uvicorn, LiteLLM, HTTPX
- **Agent Runtime:** LangGraph, LangChain, MCP Python SDK (stdio, read-only tools)
- **Models:** Google Gemini (primary), optional Ollama (local fallback)
- **Data & RAG:** PostgreSQL + pgvector (Neon hosted; local database for development), SQLAlchemy, Alembic
- **Observability:** OpenTelemetry, Prometheus, Grafana, Jaeger
- **UI & DevSecOps:** Streamlit, Docker Compose, Render, Terraform, GitHub Actions

---

## Documentation

- [Architecture](docs/architecture.md)
- [LLM Gateway walkthrough](docs/llm-gateway.md)
- [RAG pipeline](docs/rag.md)
- [Evaluation strategy](docs/evaluation.md)
- [Observability](docs/observability.md)
- [Security model](docs/security.md)
- [Deployment](docs/deployment.md)
- [Local development](docs/local-development.md)
- [Operations runbook](docs/operations-runbook.md)
