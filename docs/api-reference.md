# API Reference

This document describes the HTTP interfaces currently registered by the FastAPI applications. The interactive OpenAPI documents are available from a running service at `/docs`; the exact public base URLs depend on the deployment.

## Service map

| Service | Local base URL | OpenAPI UI |
|---|---|---|
| AgentShield API | `http://localhost:8000` | `http://localhost:8000/docs` |
| LLM Gateway | `http://localhost:8001` | `http://localhost:8001/docs` |

The dashboard is a Streamlit application, not an OpenAPI service.

## Authentication model

### AgentShield API

- Routes under `/api/` use a Bearer token when `AGENTSHIELD_API_TOKEN` is configured.
- In `AGENTSHIELD_ENV=production`, the API returns HTTP 503 if the token is not configured.
- The root health endpoint and Prometheus `/metrics` endpoint are outside the `/api/` prefix. Restrict metrics exposure at the network or hosting layer if they should not be public.
- The Render Blueprint sets `AGENTSHIELD_DISABLE_REMEDIATION=true`; the hosted demo therefore disables scenario-control and remediation routes.

### LLM Gateway

- Inference routes use a scoped virtual API key in the `Authorization: Bearer <virtual-key>` header.
- Administrative routes require `GATEWAY_ADMIN_TOKEN`.
- In production, missing admin-token configuration causes administrative requests to fail closed with HTTP 503.
- The gateway `/health` and `/metrics` endpoints do not require a virtual key; protect them through deployment/network policy when needed.

## AgentShield API

### Health and diagnostics

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Application health summary |
| GET | `/api/status` | Simulated application status |
| GET | `/api/logs` | Paginated application logs; supports `limit`, `offset`, and `severity` |
| GET | `/api/metrics` | Simulated application metrics |
| GET | `/api/database/health` | Simulated database health |
| GET | `/api/deployments` | Deployment history; supports `limit` |
| GET | `/api/investigations/metrics` | Agent investigation counters and timings |
| GET | `/metrics` | Prometheus metrics exposition |
| GET | `/api/platform/health` | Platform database, RAG document count, and gateway configuration summary |

### Incident investigation and demo

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/demo/request` | Executes a request against the simulated application |
| POST | `/api/investigate` | Runs the AgentShield investigation workflow |
| POST | `/api/incidents/{scenario}` | Activates a supported simulated incident |

Supported scenario identifiers are defined by the `ScenarioName` enum in `app/models.py`. The dashboard currently exposes five primary demo scenarios: `database_failure`, `high_latency`, `http_500`, `bad_deployment`, and `malicious_log`. The broader evaluation dataset contains additional cases. These are simulation fixtures, not integrations with arbitrary production systems.

Example investigation request:

```bash
curl -X POST "http://localhost:8000/api/investigate" \
  -H "Authorization: Bearer $AGENTSHIELD_API_TOKEN"
```

### RAG and platform data

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/platform/rag/documents` | Lists indexed runbook documents; seeds bundled runbooks when the index is empty |
| POST | `/api/platform/rag/ingest` | Ingests or updates a document |
| POST | `/api/platform/rag/query` | Retrieves relevant chunks |
| GET | `/api/platform/audit` | Lists recent platform audit events |

Ingestion request:

```json
{
  "source_uri": "runbook://database/connection-pool",
  "title": "Database connection pool troubleshooting",
  "category": "operations",
  "content": "Document text to index..."
}
```

Retrieval request:

```json
{
  "query": "How should I investigate database connection exhaustion?",
  "top_k": 3,
  "category": "operations"
}
```

The RAG service uses the configured deterministic 384-dimensional feature-hashed embedder. It is useful for repeatable local retrieval and CI, but it is not a semantic embedding model trained for production retrieval quality.

### Approval and remediation routes

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/approvals` | Creates a time-limited approval for an allowlisted incident/action pair |
| POST | `/api/approvals/reject` | Rejects a pending approval |
| POST | `/api/remediation/execute` | Consumes a valid approval and runs the configured remediation validation/execution path |

These routes are intentionally disabled in the Render hosted-demo configuration. In local development, approvals are single-use and expire after five minutes. Only allowlisted incident/action combinations are accepted. Do not enable remediation in a public deployment without reviewing the threat model, sandbox isolation, operator authorization, and recovery procedures.

## LLM Gateway API

### Health and inference

| Method | Path | Authentication | Purpose |
|---|---|---|---|
| GET | `/health` | None | Database/provider configuration health |
| GET | `/metrics` | None | Prometheus metrics |
| POST | `/v1/chat/completions` | Virtual API key | OpenAI-style chat completion request |
| GET | `/v1/usage` | Virtual API key | Usage summary for the key's agent |

Example request:

```bash
curl -X POST "http://localhost:8001/v1/chat/completions" \
  -H "Authorization: Bearer $AGENT_GATEWAY_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "gemini-2.5-flash-lite",
    "messages": [
      {"role": "user", "content": "Summarize the purpose of an LLM gateway."}
    ],
    "temperature": 0,
    "allow_fallback": true
  }'
```

The model must be registered or resolvable by the gateway configuration, and the virtual key must permit it. Provider availability, credentials, and fallback configuration determine whether a request can complete.

### Administrative routes

All administrative routes require `Authorization: Bearer <GATEWAY_ADMIN_TOKEN>`.

| Method | Path | Purpose |
|---|---|---|
| POST | `/admin/keys` | Issues a scoped virtual key |
| GET | `/admin/keys` | Lists key metadata (not raw secrets) |
| POST | `/admin/keys/{key_id}/revoke` | Revokes a virtual key |
| GET | `/admin/usage` | Lists aggregate usage |
| GET | `/admin/audit` | Lists recent audit events |

A newly issued raw virtual key is returned once by the key-creation response. Store it in a secret manager; it cannot be recovered from the SHA-256 hash stored by the application.

## Error handling

The APIs use standard HTTP status codes. Common responses include:

- `400`: invalid scenario, malformed business input, or invalid approval/action.
- `401`: missing or invalid bearer token.
- `403`: authenticated key is not allowed to access the requested model/resource.
- `429`: rate limit or configured usage budget exceeded.
- `500`: unhandled application or validation failure.
- `502`: provider request failed after gateway handling.
- `503`: required production authentication is not configured, or hosted-demo functionality is intentionally disabled.

For exact request/response schemas, use the OpenAPI page generated by the running service.
