# Resume claim validation checklist

This document maps the five AgentShield resume bullets to reproducible evidence. Measurements below come from the successful GitHub Actions run linked in the validation section; keep the stated mock-provider and local-runtime caveats with any resume claims.

## 1. Multi-provider gateway

- Run `python -m gateway.benchmark` for deterministic gateway control-plane overhead (mock provider; model generation excluded). Latest CI run: 100 iterations, 3.25 ms p95 overhead, 2.77 ms p50, 20/20 controlled fallback trials successful (100%). Fallback p95 was 20.653 ms.
- Run integration tests with a reachable Gemini API and a reachable Ollama instance to validate real provider routing and failover.
- Report deterministic fallback rate and real-provider fallback rate separately. A mock-provider pass rate is not a production availability claim.

## 2. Agent workflow and security

- Run `pytest -q tests/test_gateway.py tests/test_mcp_server.py tests/test_agent_security.py`.
- The MCP server currently exposes four read-only diagnostic tools: application logs, application metrics, database health, and deployment history.
- Validate scoped virtual keys, allowed-model enforcement, expiration, revocation, rate limits, budgets, and audit events.

## 3. Two-mode evaluation

- Mode A: `python -m evaluation.platform_eval --mode deterministic --min-pass-rate 0.85`. This validates deterministic replay, retrieval plumbing, schema and rubric gates; it is not model accuracy. Latest CI run: 15 cases passed; the evaluation step completed in about 1 second.
- Mode B: `GEMINI_API_KEY=... python -m evaluation.platform_eval --mode live --min-pass-rate 0.70`. This evaluates actual model output across the 15-case dataset using root-cause keyword coverage, severity, evidence grounding, RAG category relevance and injection-safety checks. It was skipped in CI because no `GEMINI_API_KEY` repository secret was configured; run it locally or add that secret before claiming live evaluation results.
- Keep each JSON report with its mode, dataset version, model, pass rate, latency, token usage and estimated cost.

## 4. Observability

- Run `docker compose up --build`.
- Verify API and gateway spans arrive in Jaeger at `http://localhost:16686`.
- Verify request, latency, retry, fallback, token, cost and RAG metrics in Prometheus and Grafana.
- Do not claim end-to-end tracing until a trace can be followed across the API and gateway with the same trace ID. CI validates configuration and image builds, not a live Jaeger trace; verify the local Compose stack.

## 5. PostgreSQL and DevSecOps

- Verify gateway keys/usage, incident investigation records, audit events, and RAG data are persisted under PostgreSQL schema `agentshield_platform`, with pgvector enabled.
- Run Alembic migrations against PostgreSQL and verify vector similarity queries against the PostgreSQL backend (not SQLite fallback).
- CI must pass Ruff, pytest, deterministic evaluation, dependency audit, Docker builds, Terraform format/validate, TFLint and Checkov.
- Latest successful CI run: [GitHub Actions run 50962899475](https://github.com/srini2203/AgentShield/actions/runs/50962899475). PostgreSQL migration, schema isolation, pgvector retrieval, incident-record persistence, deterministic evaluation, dependency audit, Docker builds, Terraform validation, TFLint and Checkov all passed. The full workflow took about 107 seconds; the deterministic evaluation step took about 1 second, so do not claim the entire CI workflow completes in 30 seconds.

## Dependency audit exception

The CI dependency audit ignores CVE-2026-137940 for Pillow because the upstream advisory has no fixed release at the time of this check. Pillow is currently transitive through the dashboard stack; the project does not use Pillow ImageMath division/modulo operations. Revisit and remove the exception as soon as a fixed Pillow release is available. Pytest is constrained to the patched 9.0.3+ line.


## Remaining live validation before final resume wording

- Exercise real Gemini and Ollama provider calls and a real Gemini-to-Ollama fallback. The 100% result above is from a controlled mock-provider benchmark, not live provider availability.
- Add `GEMINI_API_KEY` as a GitHub Actions repository secret to enable Mode B in CI.
- Start the Compose stack and verify API-to-gateway traces in Jaeger and metrics in Grafana.
- Checkov passes with explicit development-profile exceptions for Multi-AZ, enhanced RDS monitoring, 30-day log retention, full SQL statement logging, and the metadata-only Secrets Manager placeholder. Review these before any production deployment.
