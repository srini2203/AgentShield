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
- **Render Free-Tier Production Considerations:**
  - Running Prometheus, Grafana, OTel Collector, and Jaeger as separate Render free-tier services is unsuitable for persistent telemetry (services spin down and free tier provides no persistent disk).
  - **Local full stack:** `docker compose up --build` starts Prometheus (`:9090`), Grafana (`:3000`), and the pre-provisioned dashboard (`monitoring/grafana/dashboards/agentshield-platform.json`).
  - **Production OTLP export (no paid Render infra required):** Set `OTEL_EXPORTER_OTLP_ENDPOINT` (and `OTEL_EXPORTER_OTLP_INSECURE=false`) on both Render services to point to an external OTLP backend such as Grafana Cloud's free tier.
