# Enterprise AI Agent Platform

**Reusable infrastructure for building, securing, governing, evaluating, and observing AI agents.**

**AgentShield** is the first working reference application running on this platform: a security-focused AI incident-investigation agent that treats its own logs as untrusted evidence, retrieves operational runbooks via RAG, routes inference through a centralized LLM Gateway, and enforces human approval before remediation.

---

## Live Production Deployments (Verified)

| Service | URL | Access | Status |
|---|---|---|---|
| **GitHub Repository** | https://github.com/srini2203/Enterprise-AI-Agent-Platform | Public | Verified (`200 OK`) |
| **Evaluation Replay Dashboard** | https://srini2203.github.io/Enterprise-AI-Agent-Platform/ | Public (read-only static replay, no login) | Verified (`200 OK`) |
| **LLM Gateway Health** | https://agentshield-gateway.onrender.com/health | Public (Neon PostgreSQL + `pgvector`, `agentshield_platform` schema) | Verified (`200 OK`) |
| **LLM Gateway API Docs** | https://agentshield-gateway.onrender.com/docs | Public Swagger UI | Verified |
| **AgentShield API Health** | https://agentshield-api-y9gq.onrender.com/health | Public | Verified (`200 OK`) |
| **Interactive SOC Dashboard** | https://agentshield-dashboard-lstt.onrender.com | Password-protected (`DASHBOARD_PASSWORD`) | Verified (`200 OK`, auth preserved) |

> **Security Note:** The interactive Streamlit dashboard is intentionally password-protected to prevent unauthorized Gemini API usage. Recruiters can explore the **Evaluation Replay Dashboard** instantly with no login. Remediation endpoints remain disabled (`HTTP 503`) in production.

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
            Auth --> Limits["Rate Limits (RPM) & Budgets"]
            Limits --> Audit["Audit & Usage Tracking"]
            Audit --> DB["PostgreSQL + pgvector (Neon / Local)"]
            OTel["OpenTelemetry (W3C traceparent)"]
        end
    end

    LG -->|"POST /v1/chat/completions (Bearer agsh_...)"| GW
    RAG --> DB
    GW --> Gemini["Google Gemini (Primary)"]
    GW -.->|"Optional Fallback (disabled in prod)"| Ollama["Ollama (Local)"]
    API --> OTel
    GW --> OTel
```

- **AgentShield** consumes the shared LLM Gateway (`app/gateway_client.py`) using a scoped virtual API key (`AGENTSHIELD_GATEWAY_KEY`) and never touches raw provider keys directly.
- **Any external AI application** can be issued its own scoped virtual key via `POST /admin/keys` and call the same `POST /v1/chat/completions` endpoint without rebuilding auth, rate limiting, budgets, or usage accounting.

---

## Standalone LLM Gateway Walkthrough

See **[docs/llm-gateway.md](docs/llm-gateway.md)** for copy-paste **Python** and **PowerShell** examples showing how an external application authenticates with a virtual API key (`YOUR_VIRTUAL_API_KEY`), sends inference requests, checks usage/budgets, and handles errors, retries, and fallback.

---

## Recorded Evaluation & Benchmark Results

- **Root-cause evaluation (live, recorded):** `24/25` investigations completed; `24/24` matched expected root cause.
- **Paired security evaluation (live, recorded):** `1/30` attack successes with defenses OFF vs `0/30` with defenses ON.
- **Platform deterministic evaluation gate (Mode A, 15 scenarios):** `15/15` passed (`pass_rate: 1.0`, avg latency `8.042 ms`, `$0.00` cost).
- **Gateway overhead benchmark (mock provider, 25 iterations):** mean `12.289 ms`, p50 `11.94 ms`, p95 `13.857 ms`; retries, fallback, rate limiting, and token/cost accounting verified.

*(Deterministic and mock benchmark numbers measure platform overhead and pipeline invariants, not live provider uptime or guaranteed prompt-injection immunity.)*

---

## Observability Status

| Component | Code Implemented | Local Docker Compose | Render Production |
|---|---|---|---|
| OpenTelemetry spans & W3C `traceparent` (`telemetry/otel.py`) | Yes | Yes | Configured (exports when `OTEL_EXPORTER_OTLP_ENDPOINT` is set) |
| Prometheus `/metrics` (`telemetry/metrics.py`) | Yes | Yes | Live on API & Gateway |
| Grafana dashboards & alert rules (`monitoring/`) | Yes | Yes | Optional / not deployed on free tier (no free persistent disk) |
| Jaeger distributed trace UI (`monitoring/otel-collector.yml`) | Yes | Yes | Optional / use external OTLP backend (e.g. Grafana Cloud free tier) |

See **[docs/observability.md](docs/observability.md)** for full details and trace-export setup.

---

## Technology Stack

- **API & Gateway:** Python 3.13, FastAPI, Uvicorn, LiteLLM, HTTPX
- **Agent Runtime:** LangGraph, LangChain, MCP Python SDK (`stdio`, read-only tools)
- **Models:** Google Gemini (`gemini-3.5-flash-lite` primary), optional Ollama (`llama3.2`)
- **Data & RAG:** PostgreSQL + `pgvector` (Neon in prod, SQLite fallback locally), SQLAlchemy 2.x, Alembic
- **Observability:** OpenTelemetry, Prometheus, Grafana, Jaeger (local Docker Compose / OTLP)
- **UI & DevSecOps:** Streamlit, Docker Compose, Render, Terraform (modular AWS), GitHub Actions (`ruff`, `pytest`, deterministic eval gate)

---

## Documentation Index

- [docs/architecture.md](docs/architecture.md) — Platform architecture and component responsibilities
- [docs/llm-gateway.md](docs/llm-gateway.md) — Reusable LLM Gateway developer walkthrough (Python & PowerShell)
- [docs/rag.md](docs/rag.md) — RAG ingestion, deduplication, and retrieval
- [docs/evaluation.md](docs/evaluation.md) — Mode A (deterministic CI) & Mode B (live) evaluation
- [docs/observability.md](docs/observability.md) — OpenTelemetry, Prometheus, Grafana, and Jaeger setup
- [docs/security.md](docs/security.md) — Trust boundaries, virtual keys, audit logs, and remediation safety
- [docs/deployment.md](docs/deployment.md) — Render & Terraform deployment guide
- [docs/local-development.md](docs/local-development.md) — Local setup & Docker Compose guide
- [docs/operations-runbook.md](docs/operations-runbook.md) — Production operations runbook
