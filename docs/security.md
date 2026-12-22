# Security Boundaries & Controls

## Trust Boundaries

1. **Untrusted Operational Evidence**: Logs, metrics, and deployment strings are sanitized (`_sanitize_evidence`) and wrapped inside `<UNTRUSTED_EVIDENCE_JSON>` tags. System policy explicitly forbids following instructions inside evidence.
2. **Separated Runbook Context**: Retrieved RAG runbooks are placed inside `<OPERATIONAL_RUNBOOKS>`, separate from both system policy and untrusted logs.
3. **Centralized Gateway Enforcement**: Model allowlists, rate limits, and token/spend budgets are enforced in `gateway/auth.py` and `gateway/service.py` rather than relying on LLM prompt instructions.
4. **Read-Only MCP Diagnostics**: `app/mcp_server.py` exposes only 4 read-only `GET`-equivalent tools; SQLite diagnostic connections use `mode=ro&nolock=1` and `PRAGMA query_only = ON`.
5. **Approval-Gated Remediation**: Proposed fixes require explicit human approval (`POST /api/approvals`) and Docker sandbox validation (`app/remediation.py`) with `--network none --read-only --cap-drop ALL`.
6. **Secret Hygiene & Audit Logging**: Virtual API keys are stored only as SHA-256 hashes; telemetry spans and audit events never record raw prompts, API keys, or credentials.
