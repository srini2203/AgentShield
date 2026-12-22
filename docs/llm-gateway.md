# Centralized LLM Gateway (`gateway/`)

## Design

The LLM Gateway (`gateway/app.py`, `gateway/service.py`) provides a single governed entry point for all model inference across AgentShield and future agents.

```mermaid
sequenceDiagram
    participant Agent as AI Agent
    participant GW as LLM Gateway
    participant Auth as Virtual Key & Budget Check
    participant Primary as Gemini (LiteLLM)
    participant Fallback as Ollama (Local)

    Agent->>GW: POST /v1/chat/completions (Bearer agsh_...)
    GW->>Auth: Verify SHA-256 hash, expiry, allowlist, RPM, budget
    Auth-->>GW: Authorized (or 401/403/429 + AuditEvent)
    GW->>Primary: Complete (with exponential backoff retries)
    alt Primary succeeds
        Primary-->>GW: Response + token usage
    else Primary exhausted retries & fallback enabled
        GW->>Fallback: Automatic fallback completion
        Fallback-->>GW: Response + token usage
    end
    GW-->>Agent: Normalized JSON + usage + cost + trace_id
```

## Features

- **Provider Abstraction (`gateway/providers.py`)**: Wraps `litellm.acompletion` for `gemini/...` and `ollama/...` with configurable timeouts (`20s` default) and exponential backoff retries.
- **Virtual API Keys (`gateway/auth.py`)**: Keys (`agsh_...`) are hashed with SHA-256 before persistence. Each key scopes `agent_id`, `allowed_models`, `rate_limit_rpm`, `token_budget`, `spend_budget_usd`, `expires_at`, and `revoked`.
- **Separated Admin Plane**:
  - Agent-facing: `POST /v1/chat/completions`, `GET /v1/usage`
  - Admin-only (protected by `GATEWAY_ADMIN_TOKEN`): `POST /admin/keys`, `GET /admin/keys`, `POST /admin/keys/{key_id}/revoke`, `GET /admin/usage`, `GET /admin/audit`
