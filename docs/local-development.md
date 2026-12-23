# Local Development Guide

The project supports a lightweight Python workflow and a full Docker Compose workflow. Use the lightweight path for quick agent development; use Compose when validating PostgreSQL, pgvector, metrics, traces, and service-to-service networking.

## 1. Python quickstart (SQLite)

### Create an environment

PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Create a local `.env` file using the template in [configuration.md](configuration.md). The repository does not require committing this file. Set `GEMINI_API_KEY` if you want live Gemini inference.

### Start the API

```powershell
python run.py
```

The API starts at `http://127.0.0.1:8000`; interactive API documentation is at `http://127.0.0.1:8000/docs`.

When both `AGENTSHIELD_GATEWAY_URL` and `AGENTSHIELD_GATEWAY_KEY` are configured, AgentShield calls the standalone gateway over HTTP. Otherwise, the API creates an embedded `GatewayService` and a scoped AgentShield virtual key in the configured platform database.

### Start the dashboard

In a second terminal:

```powershell
.\.venv\Scripts\Activate.ps1
streamlit run dashboard/streamlit_app.py
```

The dashboard defaults to `http://localhost:8501`. Set `AGENTSHIELD_API_URL` if the API is running at a different address. If `DASHBOARD_PASSWORD` is set, the dashboard prompts for it.

### Start the standalone gateway (optional)

In a third terminal:

```powershell
.\.venv\Scripts\Activate.ps1
uvicorn gateway.app:app --host 127.0.0.1 --port 8001
```

Open `http://127.0.0.1:8001/docs` for the gateway API. To route AgentShield through this separate HTTP gateway, configure both `AGENTSHIELD_GATEWAY_URL=http://127.0.0.1:8001` and a valid `AGENTSHIELD_GATEWAY_KEY`.

## 2. Full Docker Compose stack

Create the root `.env` file first; see [configuration.md](configuration.md). Then run:

```powershell
docker compose up --build
```

This starts PostgreSQL/pgvector, the gateway, AgentShield API, dashboard, Prometheus, Grafana, Jaeger, and the OpenTelemetry Collector.

To include the optional local Ollama service:

```powershell
docker compose --profile ollama up --build
docker compose exec ollama ollama pull llama3.2
```

The Compose file starts a standalone gateway container. AgentShield uses the embedded gateway unless both `AGENTSHIELD_GATEWAY_URL` and `AGENTSHIELD_GATEWAY_KEY` are supplied. External agents can call the standalone gateway using a virtual key.

### Issue a gateway virtual key

For local Compose, the default admin token in the Compose file is intended only for local development. Replace it in `.env` before using the stack on a shared machine.

Example:

```bash
curl -X POST http://localhost:8001/admin/keys \
  -H "Authorization: Bearer $GATEWAY_ADMIN_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "local-agent",
    "agent_id": "local-agent",
    "allowed_models": ["gemini-2.5-flash-lite"],
    "rate_limit_rpm": 60,
    "token_budget": 100000,
    "spend_budget_usd": 2.0
  }'
```

The response contains a one-time raw virtual key. Store it securely. Do not commit it. Set it as `AGENTSHIELD_GATEWAY_KEY` together with `AGENTSHIELD_GATEWAY_URL=http://gateway:8001` for the API container if you want AgentShield to use the standalone gateway, then recreate the API service.

## 3. Database migrations

For the configured platform database:

```powershell
alembic upgrade head
```

Use the same database URL for the migration command and the application. Back up persistent data before applying migrations to a database containing data.

## 4. Useful commands

```powershell
docker compose ps
docker compose logs --tail=200 api
docker compose logs --tail=200 gateway
docker compose down
pytest -q
python -m evaluation.platform_eval --mode deterministic --min-pass-rate 0.85
```

See the [operations runbook](operations-runbook.md) for health checks and troubleshooting.
