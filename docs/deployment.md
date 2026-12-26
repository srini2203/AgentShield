# Deployment and Infrastructure

This repository contains two deployment paths with different scopes:

1. **Docker Compose** runs the multi-service platform locally for development and integration testing.
2. **Render Blueprints** deploy the AgentShield API, dashboard and gateway as a restricted hosted demonstration.

Neither path alone establishes production readiness. A production rollout requires environment-specific security, persistence, networking, backup, scaling, and operational controls.

## 1. Docker Compose stack

The Compose configuration defines:

| Service | Role | Local port |
|---|---|---:|
| `postgres` | PostgreSQL with pgvector and persistent named volume | 5432 |
| `gateway` | FastAPI + LiteLLM model gateway | 8001 |
| `api` | AgentShield FastAPI application | 8000 |
| `dashboard` | Streamlit operations dashboard | 8501 |
| `prometheus` | Metrics collection | 9090 |
| `grafana` | Metrics dashboards | 3000 |
| `jaeger` | Trace visualization | 16686 |
| `otel-collector` | OTLP trace receiver/exporter | 4317, 4318 |
| `ollama` | Optional local model runtime (`ollama` profile) | 11434 |

Start the default stack:

```bash
docker compose up -d --build
docker compose ps
```

Include the optional Ollama service:

```bash
docker compose --profile ollama up -d --build
docker compose exec ollama ollama pull llama3.2
```

See [configuration.md](configuration.md) for required environment variables and secret handling. Compose contains development defaults for convenience; replace them before any shared or remote deployment.

## 2. Database layout

The platform persistence layer uses PostgreSQL when `PLATFORM_DATABASE_URL` or `DATABASE_URL` is configured. Platform tables are isolated under the `agentshield_platform` schema, with the pgvector extension installed in `public`. PostgreSQL connections set the platform schema search path.

When no platform database URL is supplied, the platform persistence layer falls back to a local SQLite database. The incident simulator has a separate SQLite database configured through `AGENTSHIELD_DB_PATH`; it is not the same database as the platform's PostgreSQL store.

Run Alembic migrations against the intended database before deploying schema changes:

```bash
alembic upgrade head
```

The application also initializes ORM metadata at startup. Treat migration state and database backups as explicit deployment concerns rather than relying on startup initialization as a production migration strategy.

## 3. Terraform infrastructure

Terraform definitions are located under `infra/terraform/`. They cover AWS infrastructure components including networking, RDS PostgreSQL, KMS/Secrets Manager, and CloudWatch.

CI validation includes formatting, initialization/validation, TFLint, and Checkov. These checks validate configuration; they do not provision AWS infrastructure. Applying infrastructure requires explicit AWS credentials, a reviewed plan, and an approved environment-specific configuration.

### Development-profile exceptions

The Terraform development profile keeps some availability, monitoring, and retention settings constrained to control cost and avoid recording sensitive SQL literals. Checkov exceptions are documented at resource level. Review and override these controls before production use according to availability, audit, retention, and recovery requirements.

## 4. Render hosted platform deployment

The hosted environment is assembled from two Render Blueprints because the standalone gateway is maintained separately:

- `agentshield-api`: FastAPI reference-application API (`/health`, `/metrics`).
- `agentshield-dashboard`: password-protected Streamlit SOC and platform-operations UI.
- `agentshield-gateway`: standalone LiteLLM + FastAPI inference gateway (`/health`, `/metrics`, `/v1/chat/completions`).
- Neon PostgreSQL: shared platform database with the `agentshield_platform` schema and pgvector extension.

The main `render.yaml` describes the API and dashboard. `render-gateway.yaml` describes the gateway and shares `PLATFORM_DATABASE_URL` and `GEMINI_API_KEY` from the API service. The API and dashboard receive the public gateway base URL; the API also requires the scoped `AGENTSHIELD_GATEWAY_KEY`. Keep `PLATFORM_DATABASE_URL`, `AGENTSHIELD_GATEWAY_KEY`, `GEMINI_API_KEY`, `AGENTSHIELD_API_TOKEN`, `DASHBOARD_PASSWORD`, and `GATEWAY_ADMIN_TOKEN` in Render environment settings; never commit their values.

Before syncing the main Blueprint, preserve the existing `PLATFORM_DATABASE_URL` and `AGENTSHIELD_GATEWAY_KEY` values for variables marked `sync: false`. Do not generate replacement database credentials or virtual keys as part of a routine Blueprint sync.

### Hosted-demo restrictions and observability boundary

- `AGENTSHIELD_DISABLE_REMEDIATION=true` keeps remediation execution disabled. Scenario simulation endpoints remain available for the controlled demo.
- The simulator database path is `/tmp/agentshield.db`; it is ephemeral and must not be treated as durable incident history. Platform metadata, RAG, gateway usage, and audit records use Neon PostgreSQL.
- API and gateway expose Prometheus-format `/metrics` endpoints. The repository includes Prometheus, Grafana, Jaeger, and OTel Collector configuration for local Docker Compose; those collector/UI services are **not** deployed by the current Render Blueprints.
- OTLP traces are exported from Render only when a reachable external OTLP endpoint is explicitly configured on both API and gateway. No hosted trace backend or Grafana dashboard should be claimed until configured and verified.
- Render free web services may spin down when idle; expect cold starts and verify current plan behavior.

This is a hosted reference/demo deployment, not a fully managed multi-tenant production platform. Health checks establish process and configured database health, not successful live inference; verify an authenticated gateway request and an end-to-end investigation separately.

## 5. Production deployment checklist

Before calling a deployment production-ready:

- Use managed PostgreSQL with TLS, private networking, backups, and tested restore procedures.
- Apply database migrations as a controlled release step.
- Store credentials in a secret manager and rotate them periodically.
- Enforce authentication and authorization on every administrative surface.
- Put internal metrics and trace interfaces behind network controls and authentication.
- Define resource limits, autoscaling, health checks, and availability targets.
- Validate real provider inference, timeout/retry behavior, and provider fallback.
- Verify end-to-end trace propagation and useful operational dashboards.
- Define log retention, audit retention, incident response, and data deletion policies.
- Test failure recovery and restore procedures.
- Review the threat model before enabling any remediation execution path.
