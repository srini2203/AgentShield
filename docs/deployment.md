# Deployment and Infrastructure

This repository contains two deployment paths with different scopes:

1. **Docker Compose** runs the multi-service platform locally for development and integration testing.
2. **Render Blueprint** deploys the AgentShield API and dashboard as a restricted hosted demonstration.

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

## 4. Render hosted demonstration

The current `render.yaml` defines two free web services:

- `agentshield-api`: FastAPI application with `/health` health check.
- `agentshield-dashboard`: Streamlit dashboard with password protection.

The Blueprint generates the API token and dashboard password and requires `GEMINI_API_KEY` to be supplied in Render's environment configuration.

### Hosted-demo restrictions

- `AGENTSHIELD_DISABLE_REMEDIATION=true` disables scenario activation/control and remediation endpoints in the hosted API.
- The simulator database path is `/tmp/agentshield.db`. This is ephemeral storage and is not suitable for durable incident history.
- The Blueprint does not provision the standalone gateway, PostgreSQL/pgvector, Prometheus, Grafana, Jaeger, or the OpenTelemetry Collector.
- Render free web services may spin down when idle; expect cold starts and verify the current plan behavior.

Consequently, the existing Render deployment is an AgentShield demo deployment, not the full multi-service Enterprise AI Agent Platform deployment. Do not publish gateway, database, or observability URLs until those services have been separately deployed and secured.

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
