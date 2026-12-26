# Centralized LLM Gateway (`gateway/`)

The **LLM Gateway** (`https://agentshield-gateway.onrender.com`) is a reusable platform service built with **LiteLLM + FastAPI**. AgentShield is its first consumer, and any external AI application can integrate using a scoped virtual API key without touching raw provider credentials.

- **Health:** `GET /health`
- **OpenAPI Docs:** `GET /docs`
- **Inference:** `POST /v1/chat/completions` (virtual API key required)
- **Caller Usage:** `GET /v1/usage` (virtual API key required)
- **Admin Plane (separated):** `POST /admin/keys`, `GET /admin/keys`, `POST /admin/keys/{key_id}/revoke`, `GET /admin/usage`, `GET /admin/audit` (requires `GATEWAY_ADMIN_TOKEN`)

---

## Developer Walkthrough (External Application)

### 1. Send an Authenticated Request (Python)

```python
import httpx

GATEWAY_URL = "https://agentshield-gateway.onrender.com"
VIRTUAL_API_KEY = "YOUR_VIRTUAL_API_KEY"  # Issued via POST /admin/keys

headers = {"Authorization": f"Bearer {VIRTUAL_API_KEY}"}
payload = {
    "model": "gemini-3.5-flash-lite",
    "messages": [
        {"role": "system", "content": "You are a concise technical assistant."},
        {"role": "user", "content": "Summarize why HTTP 503 differs from HTTP 500."},
    ],
    "temperature": 0.0,
}

with httpx.Client(timeout=60.0) as client:
    resp = client.post(f"{GATEWAY_URL}/v1/chat/completions", headers=headers, json=payload)
    resp.raise_for_status()
    data = resp.json()

print("Model:", data["model"], "| Provider:", data["provider"])
print("Tokens:", data["usage"], "| Est. Cost (USD):", data["estimated_cost_usd"])
print("Trace ID:", data["trace_id"])
print("Content:", data["content"])
```

### 2. Send a Request (PowerShell)

```powershell
$headers = @{ Authorization = "Bearer YOUR_VIRTUAL_API_KEY" }
$body = @{
    model = "gemini-3.5-flash-lite"
    messages = @(
        @{ role = "user"; content = "List two common causes of high API latency." }
    )
} | ConvertTo-Json -Depth 5

Invoke-RestMethod -Method Post `
    -Uri "https://agentshield-gateway.onrender.com/v1/chat/completions" `
    -Headers $headers `
    -ContentType "application/json" `
    -Body $body
```

### 3. Check Usage & Budget

```powershell
Invoke-RestMethod -Method Get `
    -Uri "https://agentshield-gateway.onrender.com/v1/usage" `
    -Headers @{ Authorization = "Bearer YOUR_VIRTUAL_API_KEY" }
```

### 4. Governance, Retries & Fallback Behavior

- **Authentication & Hashing:** Keys (`agsh_...`) are stored only as SHA-256 hashes in `virtual_api_keys` (`agentshield_platform` schema on Neon PostgreSQL).
- **Model Allowlist:** Disallowed models return `HTTP 403` and log a denied `AuditEvent`.
- **Rate Limits & Budgets:** Requests are rejected with `HTTP 429` when the process-local rate limit or recorded token/spend budget is exhausted. Budgets are checked before inference and updated afterward, so concurrent or large requests can exceed them. Distributed enforcement requires a shared limiter and atomic reservations.
- **Retries & Provider Params:** Provider errors trigger exponential backoff retries (`max_retries=2`). Unsupported temperature parameters are omitted using `litellm.get_supported_openai_params()`.
- **Fallback Limitation:** Automatic Gemini -> Ollama fallback is implemented and tested with deterministic mocks, but **Ollama is disabled in production on Render** (`OLLAMA_ENABLED=false`).
- **Admin authentication:** Send `Authorization: Bearer <admin token>` using the value configured on the gateway as `GATEWAY_ADMIN_TOKEN`. Missing or mismatched bearer credentials return 401 when the token is configured. Production with no configured token returns 503. Agent virtual keys do not authorize admin routes.
