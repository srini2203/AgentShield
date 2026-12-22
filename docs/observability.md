# Observability (`telemetry/` & `monitoring/`)

## Trace and metrics flow

- FastAPI API and gateway middleware create HTTP server spans and extract W3C `traceparent` context.
- The AgentShield gateway client propagates the active trace context to the gateway; gateway inference creates child spans.
- Set `OTEL_EXPORTER_OTLP_ENDPOINT` to export spans through the OpenTelemetry Collector. Docker Compose routes traces to Jaeger.
- Prometheus scrapes `/metrics` from the API and gateway; Grafana provisions both Prometheus and Jaeger datasources.

## Local trace UI

Run `docker compose up --build` and open Jaeger at `http://localhost:16686`. Grafana is available at `http://localhost:3000` and Prometheus at `http://localhost:9090`.

## Metrics

The platform exports gateway requests, latency histograms, retries, fallbacks, rate-limit rejections, tokens, estimated cost, agent investigations, MCP tool calls, and RAG retrieval latency/chunks.

## Privacy

Spans and metrics must not record raw prompts, evidence payloads, or API keys. HTTP spans record method, path, status code and exception metadata only.
