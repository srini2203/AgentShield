# Observability (`telemetry/` & `monitoring/`)

## Distributed Trace Flow

```mermaid
flowchart LR
    API["agentshield-api (FastAPI + LangGraph)"] -->|"W3C traceparent"| GW["agentshield-gateway (LiteLLM)"]
    API -->|"/metrics"| Prom["Prometheus"]
    GW -->|"/metrics"| Prom
    Prom --> Graf["Grafana"]
    API -.->|"OTLP gRPC"| Collector["OTel Collector / Jaeger"]
    GW -.->|"OTLP gRPC"| Collector
```

- **OpenTelemetry (`telemetry/otel.py`):**
  - `instrument_fastapi_app(application, service_name)` initializes `TracerProvider` with the distinct service name (`agentshield-api` vs `agentshield-gateway`) and extracts inbound W3C `traceparent` headers.
  - `app/gateway_client.py` injects outbound `traceparent` headers into every `POST /v1/chat/completions` call so gateway spans share the same `trace_id`.
  - **Privacy:** Spans never record raw prompts, evidence payloads, API keys, or authorization headers.
- **Prometheus (`telemetry/metrics.py`):**
  - Both API and Gateway expose `/metrics` with bounded labels (`agent_id`, `model`, `provider`, `status`, `tool_name`, `backend`).
  - No unbounded labels (no raw trace IDs or request IDs).
- **Hosted Render boundary:**
  - The API and gateway expose `/metrics`, but the current Render Blueprints do not run a Prometheus scraper or Grafana UI. Metrics endpoints are not the same as collected/retained dashboards.
  - The current Render deployment does not run an OTel Collector or Jaeger. No hosted trace UI is available until an external OTLP backend is configured and verified.
  - To export hosted traces, set `OTEL_EXPORTER_OTLP_ENDPOINT` on **both** API and gateway to a reachable OTLP/gRPC endpoint and configure the transport/security settings required by that provider. Keep exporter credentials in Render secrets. Confirm spans arrive in the backend before claiming distributed tracing is live.
  - **Local full stack:** `docker compose up --build` starts Prometheus (`:9090`), Grafana (`:3000`), OTel Collector, and Jaeger (`:16686`) with the provisioned dashboard at `monitoring/grafana/dashboards/agentshield-platform.json`.
