# Resume claim validation checklist

This document maps the five proposed AgentShield resume bullets to reproducible evidence. Do not copy target metrics into a resume until the corresponding measured run is saved and reviewed.

## 1. Multi-provider gateway

- Run `python -m gateway.benchmark` for deterministic gateway control-plane overhead (mock provider; model generation excluded).
- Run integration tests with a reachable Gemini API and a reachable Ollama instance to validate real provider routing and failover.
- Report deterministic fallback rate and real-provider fallback rate separately. A mock-provider pass rate is not a production availability claim.

## 2. Agent workflow and security

- Run `pytest -q tests/test_gateway.py tests/test_mcp_server.py tests/test_agent_security.py`.
- The MCP server currently exposes four read-only diagnostic tools: application logs, application metrics, database health, and deployment history.
- Validate scoped virtual keys, allowed-model enforcement, expiration, revocation, rate limits, budgets, and audit events.

## 3. Two-mode evaluation

- Mode A: `python -m evaluation.platform_eval --mode deterministic --min-pass-rate 0.85`. This validates deterministic replay, retrieval plumbing, schema and rubric gates; it is not model accuracy.
- Mode B: `GEMINI_API_KEY=... python -m evaluation.platform_eval --mode live --min-pass-rate 0.70`. This evaluates actual model output across the 15-case dataset using root-cause keyword coverage, severity, evidence grounding, RAG category relevance and injection-safety checks.
- Keep each JSON report with its mode, dataset version, model, pass rate, latency, token usage and estimated cost.

## 4. Observability

- Run `docker compose up --build`.
- Verify API and gateway spans arrive in Jaeger at `http://localhost:16686`.
- Verify request, latency, retry, fallback, token, cost and RAG metrics in Prometheus and Grafana.
- Do not claim end-to-end tracing until a trace can be followed across the API and gateway with the same trace ID.

## 5. PostgreSQL and DevSecOps

- Verify gateway keys/usage, incident investigation records, audit events, and RAG data are persisted under PostgreSQL schema `agentshield_platform`, with pgvector enabled.
- Run Alembic migrations against PostgreSQL and verify vector similarity queries against the PostgreSQL backend (not SQLite fallback).
- CI must pass Ruff, pytest, deterministic evaluation, dependency audit, Docker builds, Terraform format/validate, TFLint and Checkov.
- Record CI wall-clock duration from a completed GitHub Actions run; do not assume a 30-second runtime.

## Dependency audit exception

The CI dependency audit ignores CVE-2026-137940 for Pillow because the upstream advisory has no fixed release at the time of this check. Pillow is currently transitive through the dashboard stack; the project does not use Pillow ImageMath division/modulo operations. Revisit and remove the exception as soon as a fixed Pillow release is available. Pytest is constrained to the patched 9.0.3+ line.
