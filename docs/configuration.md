# Configuration and Secrets

Configuration is supplied through environment variables. For local development, place values in an untracked `.env` file in the repository root; Docker Compose reads this file automatically. Do not commit real credentials.

## Core configuration

| Variable | Used by | Purpose |
|---|---|---|
| `AGENTSHIELD_ENV` | API, dashboard, gateway | Set to `production` to enable production authentication checks |
| `GEMINI_API_KEY` | API, gateway | Credential for Gemini inference |
| `PLATFORM_DATABASE_URL` | API, gateway | SQLAlchemy URL for platform persistence |
| `DATABASE_URL` | Platform DB | Secondary database URL fallback if `PLATFORM_DATABASE_URL` is unset |
| `AGENTSHIELD_DB_PATH` | AgentShield API | SQLite file for incident simulator state, logs, and approvals |
| `AGENTSHIELD_API_TOKEN` | API, dashboard | Bearer token protecting AgentShield `/api/*` routes |
| `DASHBOARD_PASSWORD` | Dashboard | Password gate for the Streamlit dashboard |
| `AGENTSHIELD_API_URL` | Dashboard | Base URL of the AgentShield API |
| `AGENTSHIELD_GATEWAY_URL` | API | Base URL of the standalone LLM Gateway |
| `AGENTSHIELD_GATEWAY_KEY` | API | Scoped virtual key used by AgentShield when calling the gateway |
| `AGENTSHIELD_DISABLE_REMEDIATION` | API | Set to `true` to disable incident controls and remediation endpoints |

## Gateway configuration

| Variable | Purpose |
|---|---|
| `GATEWAY_ADMIN_TOKEN` | Protects key-management, usage-administration, and audit endpoints |
| `OLLAMA_ENABLED` | Set to `true` to enable the optional Ollama provider |
| `OLLAMA_API_BASE` | Ollama server URL; Compose uses `http://ollama:11434` inside the network |

The gateway model registry is defined in `gateway/config.py`. A model must be registered/resolvable and included in the caller's virtual-key allowlist.

## Database configuration

| Variable | Purpose |
|---|---|
| `POSTGRES_USER` | Compose PostgreSQL username |
| `POSTGRES_PASSWORD` | Compose PostgreSQL password |
| `POSTGRES_DB` | Compose PostgreSQL database name |

When `PLATFORM_DATABASE_URL` is not set, the platform database uses a local SQLite file at `data/platform.db`. The incident simulator has its own SQLite database configured separately through `AGENTSHIELD_DB_PATH`.

For PostgreSQL, platform tables are isolated in the `agentshield_platform` schema and pgvector is enabled in the database. Alembic migrations are available for schema evolution.

## Observability configuration

| Variable | Purpose |
|---|---|
| `OTEL_EXPORTER_OTLP_ENDPOINT` | OpenTelemetry Collector OTLP endpoint |
| `OTEL_EXPORTER_OTLP_INSECURE` | Enables insecure OTLP transport for local Compose networking |

The local Compose stack routes OTLP traffic to `otel-collector:4317`. Use secure transport and authenticated endpoints for remote environments.

## Local development template

Create `.env` with values appropriate for your environment:

```dotenv
AGENTSHIELD_ENV=development
GEMINI_API_KEY=
AGENTSHIELD_API_TOKEN=
DASHBOARD_PASSWORD=
GATEWAY_ADMIN_TOKEN=local-admin-change-me
AGENTSHIELD_GATEWAY_KEY=
AGENTSHIELD_DISABLE_REMEDIATION=true

POSTGRES_USER=agentshield
POSTGRES_PASSWORD=replace-with-a-local-password
POSTGRES_DB=agentshield_platform
PLATFORM_DATABASE_URL=postgresql+psycopg://agentshield:replace-with-a-local-password@postgres:5432/agentshield_platform

OLLAMA_ENABLED=false
OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317
OTEL_EXPORTER_OTLP_INSECURE=true
```

This is a template, not a production-ready secret set. For Python processes running directly on the host rather than inside Compose, use a host-reachable database URL and service addresses (for example, `localhost` instead of Compose service names).

## Production secret handling

- Generate unique, high-entropy tokens; do not reuse development values.
- Store secrets in the hosting provider's secret/environment-variable manager.
- Do not place secrets in source code, README examples, Docker build arguments, screenshots, logs, or committed `.env` files.
- Rotate exposed credentials immediately and revoke compromised virtual keys.
- Use a managed database with backups, TLS, restricted network access, and a documented retention policy.
- Do not expose administrative or observability endpoints without authentication and network controls.

## Render hosted platform

The hosted environment uses two Blueprints:

- `render.yaml`: API and password-protected dashboard.
- `render-gateway.yaml`: standalone LLM Gateway.

The API and gateway share the Neon `PLATFORM_DATABASE_URL`; the API calls the gateway through `AGENTSHIELD_GATEWAY_URL` using the scoped `AGENTSHIELD_GATEWAY_KEY`. The dashboard uses `AGENTSHIELD_API_URL` and `AGENTSHIELD_GATEWAY_URL` to display API, platform-database, and gateway health/usage. The main Blueprint marks existing database and virtual-key values as `sync: false`; preserve the current Render values when syncing it.

The API and gateway expose `/metrics`, but the current Render Blueprints do not deploy Prometheus, Grafana, Jaeger, or an OTel Collector. Configure a reachable external OTLP endpoint on both services before expecting hosted traces. The local Docker Compose stack remains the bundled Prometheus/Grafana/Jaeger environment.

The simulator SQLite database uses `/tmp/agentshield.db` and is ephemeral. Platform tables, gateway usage, RAG data, and audit records use Neon PostgreSQL. Remediation remains disabled in the hosted API.
