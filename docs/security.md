# Security Boundaries and Controls

This document describes controls implemented in the repository and distinguishes them from controls that still require deployment-level validation.

## Trust boundaries and implemented controls

1. **Untrusted operational evidence** — diagnostic logs, metrics, and deployment data are bounded and sanitized before being passed to the model. Evidence is clearly delimited as untrusted content; the system instructions tell the model not to follow instructions contained in evidence.
2. **Separated runbook context** — retrieved RAG runbooks are placed in a separate context section from untrusted logs and system policy.
3. **Gateway policy enforcement** — virtual API keys are checked centrally for expiry, revocation, model allowlists, rate limits, and configured token/spend budgets.
4. **Read-only MCP diagnostics** — the MCP server exposes four allowlisted read-only diagnostic tools for application logs, metrics, database health, and deployment history. The SQLite diagnostic connection is opened read-only.
5. **Approval-gated remediation** — the local application creates pending records for allowlisted incident/action combinations. Execution consumes a record once within five minutes and performs sandbox validation. The shared API bearer token does not establish a distinct human approver or enforce separation of duties. Operators must review requests before execution.
6. **Secret hygiene and audit events** — virtual API keys are stored as SHA-256 hashes; audit events capture administrative and platform actions. Telemetry is designed not to record raw prompts or credentials.
7. **Hosted demo restrictions** — the Render Blueprint sets `AGENTSHIELD_DISABLE_REMEDIATION=true`, and the dashboard requires a configured password.

## Authentication surfaces

- AgentShield `/api/*` routes use `AGENTSHIELD_API_TOKEN` when configured. In production mode, the API fails closed if the token is missing.
- The Streamlit dashboard uses `DASHBOARD_PASSWORD`; production mode refuses to start without it.
- Gateway inference routes use scoped virtual API keys.
- Gateway administrative routes use `GATEWAY_ADMIN_TOKEN`; production mode fails closed if it is missing.
- Health and Prometheus metrics routes are not all authenticated by application middleware. Restrict internal endpoints at the reverse proxy, hosting, or network layer where appropriate.

See [configuration.md](configuration.md) and [api-reference.md](api-reference.md) for the exact variable names and routes.

## Important limitations

- Prompt-injection defenses are layered input hygiene and context separation, not a proof of immunity to prompt injection.
- Read-only MCP tools constrain the diagnostic tool surface, but do not establish the security of every possible external integration.
- The current RAG embedder is deterministic feature hashing, not a pretrained semantic embedding model.
- The hosted Render deployment uses ephemeral `/tmp` simulator SQLite state and a separate PostgreSQL platform store. The local observability stack is not included in the Render Blueprints.
- The hosted demo disables remediation. Do not enable remediation on a public deployment without reviewing operator identity, authorization, sandbox isolation, network policy, action allowlists, idempotency, audit, and recovery controls.
- A local Docker sandbox validation path is not equivalent to a hardened multi-tenant execution environment.

## Production security checklist

- Use unique high-entropy secrets from a managed secret store.
- Enforce TLS and private connectivity for database and internal service traffic.
- Keep admin APIs and observability consoles private or strongly authenticated.
- Apply least-privilege database and cloud IAM policies.
- Rotate keys, revoke unused virtual keys, and monitor audit events.
- Define data retention, deletion, and backup policies.
- Validate dependencies and container images continuously.
- Perform threat modeling and security testing before exposing additional tools or enabling remediation.
