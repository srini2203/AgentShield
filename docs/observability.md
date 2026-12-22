# Observability (`telemetry/` & `monitoring/`)

## Flow

```mermaid
flowchart LR
    API["AgentShield API (:8000)"] -->|"W3C traceparent"| GW["LLM Gateway (:8001)"]
    API -->|"/metrics"| Prom["Prometheus (:9090)"]
    GW -->|"/metrics"| Prom
    Prom --> Graf["Grafana (:3000)"]
```

- **OpenTelemetry (`telemetry/otel.py`)**: Propagates W3C `traceparent` headers from `app/gateway_client.py` into `gateway/app.py`, linking agent spans (`agent.investigate_incident`, `agent.gather_evidence`) with gateway spans (`gateway.chat_completion`) and RAG spans (`rag.retrieve`).
- **Prometheus (`telemetry/metrics.py`)**: Exposes `/metrics` on both services covering gateway requests, latency histograms, retries, fallbacks, rate-limit rejections, tokens, estimated cost, agent investigations, MCP tool calls, and RAG retrieval latency/chunks.
- **Grafana & Alerts (`monitoring/`)**: Pre-provisioned Prometheus datasource, dashboard (`agentshield-platform.json`), and alert rules (`alerts.yml`).
- **Privacy**: Spans and metrics never record raw prompts, evidence payloads, or API keys.
