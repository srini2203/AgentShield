# Enterprise AI Agent Platform

A modular platform for building, orchestrating, securing, evaluating, and monitoring AI agents and LLM-powered applications.

The platform combines a centralized multi-provider LLM gateway with an agent runtime, retrieval infrastructure, evaluation workflows, and operational observability. **AgentShield** is the reference incident-investigation agent built on the platform.

## Overview

Running AI agents reliably requires more than connecting an application to an LLM. Applications need governed model access, provider resilience, scoped tool permissions, quality checks, persistent knowledge, and visibility into execution.

This project brings those capabilities together:

- **LLM gateway:** centralized access to Gemini and optional local Ollama models.
- **Agent orchestration:** a LangGraph incident-investigation workflow using MCP diagnostic tools.
- **Security and governance:** virtual API keys, model allowlists, rate limits, usage budgets, audit events, and human approval boundaries.
- **Retrieval:** RAG services backed by PostgreSQL and pgvector.
- **Evaluation:** deterministic CI evaluation and optional live LLM evaluation.
- **Observability:** OpenTelemetry instrumentation with Prometheus, Grafana, and Jaeger components.
- **Infrastructure:** Docker Compose for local services and Terraform definitions under `infra/terraform/`.

## Documentation

The documentation set includes architecture, API reference, configuration, local development, deployment, operations, security, RAG, evaluation, and observability guides.

- **[Documentation index](docs/README.md)** — start here.
- [Architecture](docs/architecture.md)
- [API reference](docs/api-reference.md)
- [Configuration and secrets](docs/configuration.md)
- [Local development](docs/local-development.md)
- [Deployment and infrastructure](docs/deployment.md)
- [Operations runbook](docs/operations-runbook.md)
- [LLM gateway](docs/llm-gateway.md)
- [RAG pipeline](docs/rag.md)
- [Evaluation](docs/evaluation.md)
- [Security](docs/security.md)
- [Observability](docs/observability.md)
- [Resume claim validation](docs/resume-claims-validation.md)

## Architecture

```mermaid
flowchart TD
    C[Users / AI Applications] --> GW[LLM Gateway]
    C --> AS[AgentShield Agent]
    GW --> AUTH[Virtual Key Authentication]
    AUTH --> POLICY[Model Access and Usage Controls]
    POLICY --> GEM[Gemini]
    POLICY --> OLL[Ollama - Optional]
    AS --> LG[LangGraph Workflow]
    LG --> MCP[MCP Diagnostic Tools]
    LG --> RAG[RAG Retrieval]
    MCP --> DIAG[Application Logs, Metrics, DB Health, Deployment History]
    RAG --> VDB[(PostgreSQL + pgvector)]
    AS --> VDB
    GW --> VDB
    LG --> OTEL[OpenTelemetry]
    GW --> OTEL
    OTEL --> J[Jaeger]
    OTEL --> PM[Prometheus]
    PM --> GF[Grafana]
    EVAL[Evaluation Pipeline] --> LG
```

## Core Components

### 1. Multi-provider LLM gateway

Built with FastAPI and LiteLLM, the gateway provides a centralized interface for model access.

- Gemini as the primary provider, with optional Ollama fallback.
- Model routing and controlled provider failover.
- Virtual API keys with model-level allowlists.
- Per-key rate limits and token or spend budgets.
- Retry handling and auditable gateway usage.

### 2. Agent orchestration — AgentShield

AgentShield demonstrates how an AI agent can use the platform to investigate application incidents.

- LangGraph-based investigation workflow.
- Structured incident diagnoses with validated outputs.
- Four read-only MCP diagnostic tools for logs, metrics, database health, and deployment history.
- RAG retrieval to provide relevant operational knowledge.
- Prompt-injection defenses for untrusted diagnostic evidence.
- Human approval boundary before any remediation action.
- Persisted incident investigation records.

The current incident application uses predefined simulation scenarios. It is a demonstration and evaluation environment, not a claim that root causes for every possible production outage can already be diagnosed.

### 3. Evaluation pipeline

- Scenario-based evaluation dataset covering 15 incident cases.
- Deterministic replay mode for repeatable CI validation.
- Optional live LLM evaluation.
- Configurable pass-rate threshold for evaluation gating.

Deterministic replay validates the evaluation pipeline and expected workflow behavior; it does not independently establish live model accuracy. Live evaluation requires provider credentials.

### 4. Retrieval and data layer

- PostgreSQL for platform persistence.
- pgvector for embedding storage and similarity retrieval.
- RAG ingestion and retrieval components.
- Database migrations and a dedicated platform schema.
- SQLite remains in use for parts of the incident simulator and local development.

The current RAG embedder is a deterministic 384-dimensional feature-hashed implementation intended for repeatable local development and CI. It is not a pretrained semantic embedding model.

### 5. Observability

The project includes instrumentation and configuration for OpenTelemetry, Prometheus, Grafana, and Jaeger. End-to-end trace continuity and dashboard behavior must be verified in a running deployment before being described as runtime-validated.

### 6. Infrastructure and security

- Docker and Docker Compose service orchestration.
- Terraform infrastructure definitions under `infra/terraform/`.
- TFLint and Checkov infrastructure checks.
- Automated tests and CI validation.
- Scoped credentials, restricted diagnostic tools, and human approval controls.

## Technology Stack

| Area | Technologies |
|---|---|
| Language | Python |
| APIs | FastAPI, Uvicorn |
| LLM gateway | LiteLLM |
| Agent orchestration | LangGraph |
| Agent tool integration | MCP |
| Model providers | Google Gemini, Ollama |
| Retrieval and persistence | PostgreSQL, pgvector, SQLite |
| Evaluation | Python evaluation pipeline, pytest |
| Observability | OpenTelemetry, Prometheus, Grafana, Jaeger |
| Dashboard | Streamlit |
| Containers | Docker, Docker Compose |
| Infrastructure as code | Terraform |
| Infrastructure checks | TFLint, Checkov |

## Getting Started

### Prerequisites

- Git
- Docker Desktop with Docker Compose
- A Google Gemini API key for live Gemini inference
- Ollama is optional and can be started through the Compose profile

### 1. Clone the repository

```bash
git clone https://github.com/srini2203/Enterprise-AI-Agent-Platform.git
cd Enterprise-AI-Agent-Platform
```

### 2. Configure environment

Create an untracked `.env` file in the repository root. See the [configuration guide](docs/configuration.md) for the full variable list and a local template. Never commit real credentials.

### 3. Start the platform

Start the Docker Compose stack:

```bash
docker compose up -d --build
```

To include the optional Ollama service:

```bash
docker compose --profile ollama up -d --build
docker compose exec ollama ollama pull llama3.2
```

Check service status:

```bash
docker compose ps
```

### 4. Local service endpoints

| Component | URL |
|---|---|
| AgentShield API | http://localhost:8000 |
| LLM Gateway | http://localhost:8001 |
| Streamlit Dashboard | http://localhost:8501 |
| Prometheus | http://localhost:9090 |
| Grafana | http://localhost:3000 |
| Jaeger | http://localhost:16686 |

The availability of each endpoint depends on the corresponding Compose service starting successfully. API documentation is available at `/docs` on the AgentShield API and gateway.

## Development and Validation

Run the automated test suite:

```bash
pytest -q
```

Run the deterministic evaluation gate:

```bash
python -m evaluation.platform_eval --mode deterministic --min-pass-rate 0.85
```

Run the gateway benchmark:

```bash
python -m gateway.benchmark
```

Run live evaluation when a valid provider API key is configured:

```bash
python -m evaluation.platform_eval --mode live --min-pass-rate 0.70
```

### Benchmark interpretation

The gateway control-plane benchmark measured **3.25 ms p95 overhead** using deterministic mock providers, with **20/20 controlled fallback trials succeeding**. These measurements exclude real model generation and do not represent live provider latency or availability.

CI validation and deterministic tests do not replace local end-to-end validation of live provider calls, fallback behavior, and distributed trace continuity. See the [evaluation guide](docs/evaluation.md) and [claim validation checklist](docs/resume-claims-validation.md).

## Hosted demo status and limitations

The current `render.yaml` describes the AgentShield API and Streamlit dashboard. It does not deploy the complete Docker Compose platform: the standalone LLM gateway, PostgreSQL/pgvector, Prometheus, Grafana, Jaeger, and OpenTelemetry Collector are not included in that Blueprint. The hosted demo disables remediation and stores simulator state under `/tmp`, which is ephemeral. See the [deployment guide](docs/deployment.md) before treating the hosted service as a production deployment.

Public demo URLs should be added here only after the corresponding services are deployed and checked.

## Repository Structure

```text
.
├── app/                 # AgentShield API and incident workflow
├── gateway/             # Multi-provider LLM gateway
├── rag/                 # Retrieval-augmented generation components
├── platform_db/         # Platform database and persistence
├── evaluation/          # Evaluation datasets and pipelines
├── dashboard/           # Streamlit dashboard
├── monitoring/          # Observability configuration
├── infra/terraform/     # Infrastructure as code
├── telemetry/           # OpenTelemetry and Prometheus instrumentation
├── docs/                # Technical documentation
├── docker-compose.yml
└── README.md
```

## Project Direction

The platform provides reusable foundations for AI applications and agents: centralized model access, governed execution, retrieval, evaluation, and operational visibility. AgentShield serves as the reference agent for demonstrating these capabilities.

## License

No license is currently specified. Add a license file before permitting reuse or redistribution.
