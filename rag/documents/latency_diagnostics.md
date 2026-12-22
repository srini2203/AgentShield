# API Latency & Connection Pool Runbook

## Scope
Procedures for investigating elevated p95/average API response times and upstream dependency timeouts.

## Diagnostic Checklist
1. Compare current `average_duration_ms` in application metrics against baseline (< 50 ms for local endpoints).
2. Inspect `WARNING` logs for slow-request notices, artificial delay markers, or upstream timeout errors.
3. Distinguish **bounded application-layer latency** from **downstream database lock contention** or **external dependency timeouts**.
4. Verify whether a recent deployment changed `timeout_ms` or concurrency settings.
5. Recommend clearing latency-inducing configuration or tuning timeouts for human approval; do not alter production traffic routing automatically.
