# Operations Runbook

This runbook covers local Docker Compose operation and the restricted AgentShield hosted demo. It is not a substitute for a production service-level objective, on-call policy, or disaster-recovery plan.

## 1. Start and inspect the local stack

Start the default stack:

```bash
docker compose up -d --build
docker compose ps
```

Start with the optional Ollama service:

```bash
docker compose --profile ollama up -d --build
docker compose exec ollama ollama pull llama3.2
```

Inspect logs for a service:

```bash
docker compose logs --tail=200 api
docker compose logs --tail=200 gateway
docker compose logs --tail=200 dashboard
docker compose logs --tail=200 postgres
```

Stop the stack:

```bash
docker compose down
```

The named PostgreSQL and Ollama volumes are retained by `docker compose down`. To remove local persistent volumes as well, use `docker compose down -v`; this permanently deletes local volume data.

## 2. Health checks

| Component | Check |
|---|---|
| AgentShield API | `GET /health` on port 8000 |
| LLM Gateway | `GET /health` on port 8001 |
| Platform DB | `GET /api/platform/health` on the API |
| Prometheus | Open `http://localhost:9090` |
| Grafana | Open `http://localhost:3000` |
| Jaeger | Open `http://localhost:16686` |
| Dashboard | Open `http://localhost:8501` |

A healthy HTTP response alone does not prove the entire inference path works. Verify database connectivity, provider credentials, an authenticated gateway request, and trace propagation separately.

## 3. Common failure checks

### API or gateway container does not start

1. Run `docker compose ps` and inspect the failing service state.
2. Read its logs with `docker compose logs --tail=200 <service>`.
3. Check dependency health, environment-variable names, port conflicts, and image build output.
4. Rebuild the affected service after correcting configuration: `docker compose up -d --build <service>`.

### Gateway returns authentication errors

1. Confirm the caller sends `Authorization: Bearer <virtual-key>`.
2. Confirm the key is active, not expired or revoked, and permits the requested model.
3. Check rate-limit and token/spend budget configuration.
4. For administrative routes, use `GATEWAY_ADMIN_TOKEN`, not an agent virtual key.
5. Never paste a real key into an issue, terminal screenshot, or public log.

### Provider inference fails

1. Confirm `GEMINI_API_KEY` is configured for Gemini.
2. Confirm the requested model is registered and allowed for the virtual key.
3. Check provider/network errors and retry exhaustion in gateway logs.
4. If fallback is expected, confirm `OLLAMA_ENABLED=true`, the Ollama service is running, and the configured model has been pulled.
5. Remember that the mock-provider benchmark does not guarantee live provider availability.

### RAG returns no useful chunks

1. Check `GET /api/platform/rag/documents` for indexed documents.
2. Confirm the document category matches the query filter.
3. Verify the ingestion response and chunk count.
4. Review the current deterministic feature-hashed embedder limitation; retrieval quality is not equivalent to a production semantic embedding model.
5. Check database connectivity and retrieval errors.

### Traces or metrics are missing

1. Confirm the API and gateway can reach `otel-collector:4317` from inside the Compose network.
2. Check the collector and Jaeger logs.
3. Confirm Prometheus targets are up at `http://localhost:9090/targets`.
4. Confirm the Grafana data sources and dashboards are provisioned.
5. Trace continuity is verified only when one request can be followed across the API and gateway using the same trace context.

## 4. Hosted Render environment

The hosted reference deployment consists of three web services and a managed database:

- `agentshield-api`: FastAPI reference application.
- `agentshield-dashboard`: password-protected Streamlit SOC and platform-operations dashboard.
- `agentshield-gateway`: standalone LiteLLM inference gateway.
- Neon PostgreSQL: platform schema, RAG metadata, gateway usage, virtual keys, and audit records.

The API and gateway use the shared `PLATFORM_DATABASE_URL`. The API calls the gateway using `AGENTSHIELD_GATEWAY_URL` and its scoped `AGENTSHIELD_GATEWAY_KEY`; the dashboard uses the API and gateway URLs to show platform health and usage. `render.yaml` describes API/dashboard, while `render-gateway.yaml` describes the separately deployed gateway. Preserve existing `sync: false` secrets when syncing the main Blueprint.

Hosted restrictions and limits:

- `AGENTSHIELD_DISABLE_REMEDIATION=true` keeps remediation execution disabled. Controlled incident simulation remains available.
- The simulator SQLite path is `/tmp/agentshield.db`; it is ephemeral. Platform records are stored separately in Neon PostgreSQL.
- API and gateway expose `/metrics`. Prometheus, Grafana, Jaeger, and the OTel Collector are included for local Compose, not deployed in the current Render setup.
- Hosted OTLP traces require a reachable external OTLP backend configured on both API and gateway.
- Free web services may sleep when idle depending on the hosting plan.

After deployment, verify API, dashboard, and gateway health; authenticated platform database health; an authenticated gateway inference; and a safe end-to-end investigation. A healthy `/health` response alone does not prove live model inference. Never publish the dashboard password, API token, database URL, gateway virtual key, or admin token.

## 5. Data and recovery notes

- Local PostgreSQL data is stored in the Docker named volume `pgdata`.
- Local Ollama model data is stored in `ollama_data`.
- The incident simulator uses a separate SQLite database path.
- Back up persistent data before destructive migrations or volume removal.
- Test restore procedures before calling a backup strategy production-ready.

## 6. Security response

If a credential is exposed:

1. Revoke the affected gateway virtual key or rotate the relevant admin/API token.
2. Replace the secret in the hosting environment or local secret store.
3. Redeploy/restart affected services.
4. Review audit events and provider usage for unexpected activity.
5. Remove the secret from repository history where appropriate; deleting the latest file alone does not erase historical exposure.

## 7. Pre-release checklist

- [ ] Tests and deterministic evaluation pass.
- [ ] Database migrations complete against the intended database.
- [ ] Health checks pass for all deployed services.
- [ ] Real provider inference and fallback have been exercised if those features are advertised.
- [ ] API and gateway authentication are enabled and tested.
- [ ] Secrets are stored outside source control.
- [ ] Metrics and traces are verified in a running environment.
- [ ] Data persistence, backup, and restore behavior are understood.
- [ ] Public endpoints expose only intended functionality.
- [ ] Documentation and public links match the actual deployed services.
