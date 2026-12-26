# Enterprise AI Agent Platform

**Reusable infrastructure for building, securing, governing, evaluating, and observing AI agents.**

**AgentShield** is the reference application running on this platform. It investigates simulated incidents using read-only diagnostics, retrieves runbooks, and routes model requests through a centralized LLM Gateway. Hosted remediation is disabled.

**Portfolio release:** verified on Render and GitHub Actions on 26 December 2026. See the [release evidence](#release-evidence) for scope and limitations.

---

## Live Deployments

| Service | Access |
|---|---|
| [GitHub repository](https://github.com/srini2203/Enterprise-AI-Agent-Platform) | Public source and documentation |
| [Evaluation replay](https://srini2203.github.io/Enterprise-AI-Agent-Platform/) | Public, read-only historical results |
| [Gateway API docs](https://agentshield-gateway.onrender.com/docs) | Public OpenAPI UI |
| [Gateway health](https://agentshield-gateway.onrender.com/health) | Public process and database health |
| [AgentShield API docs](https://agentshield-api-y9gq.onrender.com/docs) | Public OpenAPI UI, protected API operations |
| [AgentShield API health](https://agentshield-api-y9gq.onrender.com/health) | Public process health |
| [Interactive SOC dashboard](https://agentshield-dashboard-lstt.onrender.com/) | Password-protected |

The API, Gateway, and Dashboard are deployed on Render. The interactive dashboard is password-protected to prevent unauthorized use of the hosted application and its provider quota. The public evaluation replay is available without login.

**Hosted safety boundary:** remediation execution remains disabled in the hosted environment. The public replay is the recommended no-login recruiter demo. Health endpoints alone do not establish model inference.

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
- Local, expiring, single-use remediation approval records. The shared API token does not independently verify a human approver. Hosted remediation is disabled.

### Data and Observability
- PostgreSQL + pgvector for platform metadata, virtual keys, audit/usage records, and RAG data.
- OpenTelemetry instrumentation and W3C trace-context propagation.
- Prometheus-compatible `/metrics` endpoints on the API and Gateway.
- Grafana, Jaeger, Prometheus, and the OTel Collector are available in the local Docker Compose stack. Hosted trace export requires an external OTLP endpoint; the full local observability stack is not deployed on Render.

---

## Validation & Evaluation

### Release evidence

- **Release:** [commit 18358ee](https://github.com/srini2203/Enterprise-AI-Agent-Platform/commit/18358eee77a9de5073d0a0b1ff95b15404a0dbbe). Render reported the API, gateway and dashboard live on this revision.
- **CI:** [run 51906715293](https://github.com/srini2203/Enterprise-AI-Agent-Platform/actions/runs/51906715293) passed Python quality and tests, PostgreSQL integration, Docker builds, and Terraform/DevSecOps checks. **102 tests passed** with one PostgreSQL test skipped in the default suite and run separately.
- **Live smoke test:** on 26 December 2026, authenticated Gemini inference and a hosted structured investigation passed with fallback disabled. Render logs confirmed HTTP 200 for the gateway and investigation requests.
- **Deterministic evaluation:** **15/15** cases passed. The gateway benchmark used mock providers and passed all controlled fallback trials.
- **Historical evaluations:** **24/25** root-cause investigations completed. The checked-in review CSV is pending manual scoring, so accuracy remains unverified. The paired security review recorded **1/30** attack successes with defenses OFF and **0/30** with defenses ON.

The live-model CI gate was skipped. The smoke test establishes a successful request, not a 15-case live accuracy score. Historical platform-data requests returned HTTP 200; the local dashboard view was also tested with healthy and unavailable services.

### Deployment boundaries

The hosted simulator uses ephemeral SQLite. Platform records use PostgreSQL and pgvector. Rate limits are process-local, budgets lack atomic reservations, and metrics endpoints are public. Hosted trace export requires an external OTLP backend. Production operation also requires backup/restore validation, stronger operator authorization and shared quota enforcement.

Deterministic and mock-provider benchmarks measure pipeline behavior. They do not guarantee live provider availability, semantic retrieval quality, or immunity to prompt injection.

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

## Quick start

For a local development environment, follow the [local development guide](docs/local-development.md). To verify the core checks without a live model:

```bash
python -m pip install -r requirements.txt
python -m pytest -q
python -m evaluation.platform_eval --mode deterministic --min-pass-rate 0.85
python -m gateway.benchmark
```

For a recruiter walkthrough, open the [public replay](https://srini2203.github.io/Enterprise-AI-Agent-Platform/), inspect the [architecture](docs/architecture.md), then review the [gateway](docs/llm-gateway.md) and [security boundaries](docs/security.md). The interactive dashboard requires authorized access.

## Documentation

- [Documentation index](docs/README.md)
- [API reference](docs/api-reference.md)
- [Configuration](docs/configuration.md)
- [Release and resume claim evidence](docs/resume-claims-validation.md)
- [Architecture](docs/architecture.md)
- [LLM Gateway walkthrough](docs/llm-gateway.md)
- [RAG pipeline](docs/rag.md)
- [Evaluation strategy](docs/evaluation.md)
- [Observability](docs/observability.md)
- [Security model](docs/security.md)
- [Deployment](docs/deployment.md)
- [Local development](docs/local-development.md)
- [Operations runbook](docs/operations-runbook.md)
