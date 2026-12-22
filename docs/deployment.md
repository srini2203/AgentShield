# Deployment & Infrastructure (`infra/terraform/` & `docker-compose.yml`)

## Containerized stack

- `postgres`: pgvector PostgreSQL with persistent storage; platform tables are created in the dedicated `agentshield_platform` schema.
- `gateway`: FastAPI + LiteLLM on port `8001`.
- `api`: AgentShield FastAPI on port `8000`.
- `dashboard`: Streamlit on port `8501`.
- `prometheus` and `grafana`: metrics collection and dashboards.
- `otel-collector` and `jaeger`: OTLP trace collection and trace UI at `http://localhost:16686`.
- `ollama`: optional local inference service under the `ollama` Compose profile.

Set `GEMINI_API_KEY`, `GATEWAY_ADMIN_TOKEN`, and the AgentShield virtual gateway key in a local, untracked `.env` file before enabling authenticated inference. Do not use the example development credentials in a public deployment.

## PostgreSQL schema isolation

Platform tables are created under `agentshield_platform`; connections use `search_path=agentshield_platform,public`. The shared pgvector extension remains in `public`. SQLite remains the default for isolated local tests.

## Terraform

Modular AWS definitions cover networking, RDS PostgreSQL, KMS/Secrets Manager, and CloudWatch. CI runs formatting, initialization/validation, TFLint, and Checkov. Terraform validation does not deploy infrastructure; deployment requires explicit AWS credentials and an approved plan.


## Checkov development-profile exceptions

The Terraform development profile keeps Multi-AZ, enhanced RDS monitoring, full SQL statement logging, and 365-day log retention disabled or constrained to avoid unnecessary cost and avoid recording sensitive query literals. These checks have explicit resource-level Checkov exception comments. Production deployment should review and override these controls according to its availability, retention, and audit requirements. The CI scan must still report zero unexcepted failed checks.
