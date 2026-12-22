# Database Incident Troubleshooting Guide

## Scope
Procedures for diagnosing database connectivity failures, connection pool exhaustion, and storage availability issues.

## Diagnostic Checklist
1. Separate **underlying database connectivity** (TCP/socket reachability, `SELECT 1`, integrity checks) from **application-layer failure flags or pool exhaustion**.
2. Inspect recent `ERROR` logs from the `database` component for connection refused, timeout, or pool saturation messages.
3. Check whether `HTTP 503 Service Unavailable` responses correlate with database health indicators.
4. Verify connection pool configuration (`pool_size`, `pool_timeout`) and active session counts before recommending a restart or pool adjustment.
5. Never run destructive SQL commands (`DROP`, `TRUNCATE`, `DELETE`) during read-only investigation.
