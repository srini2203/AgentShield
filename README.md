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
- **Infrastructure:** Docker Compose for local services and Terraform for infrastructure definitions.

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

The current incident application includes predefined simulation scenarios. It is a demonstration and evaluation environment, not a claim that root causes for every possible production outage can already be diagnosed.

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
- SQLite remains in use for parts of the incident simulator.

### 5. Observability

The project includes instrumentation and configuration for:

- OpenTelemetry traces.
- Prometheus metrics.
- Grafana dashboards.
- Jaeger trace visualization.

End-to-end trace continuity should be verified in a running local deployment before treating it as runtime-validated.

### 6. Infrastructure and security

- Docker and Docker Compose service orchestration.
- Terraform infrastructure definitions.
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

Create a `.env` file in the repository root:

```env
GEMINI_API_KEY=your_gemini_api_key
OLLAMA_ENABLED=true
```

Do not commit API keys or other secrets to source control.

### 3. Start the platform

To start the services including the optional Ollama container:

```bash
docker compose --profile ollama up -d --build
```

Check service status:

```bash
docker compose ps
```

If using the Ollama profile for the first time, pull the configured model into the Ollama service:

```bash
docker compose exec ollama ollama pull llama3.2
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

The availability of each endpoint depends on the corresponding Compose service starting successfully.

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

CI validation and deterministic tests do not replace local end-to-end validation of live provider calls, fallback behavior, and distributed trace continuity.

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
├── terraform/           # Infrastructure as code
├── docs/                # Architecture, component, and deployment guides
├── docker-compose.yml
└── README.md
```

## Project Direction

The platform is designed to provide reusable foundations for AI applications and agents: centralized model access, governed execution, retrieval, evaluation, and operational visibility. AgentShield serves as the reference agent for demonstrating these platform capabilities.

## License

No license is currently specified. Add a license file before permitting reuse or redistribution.
