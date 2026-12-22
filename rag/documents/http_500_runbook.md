# HTTP 500 Internal Server Error Runbook

## Scope
Procedures for diagnosing unhandled exceptions and elevated HTTP 500 error rates on application endpoints.

## Diagnostic Checklist
1. Check `http_500_count` and `failed_requests` in `/api/metrics` alongside `successful_requests`.
2. Inspect `ERROR` and `CRITICAL` logs for stack traces, unhandled exceptions, or active fault-injection flags.
3. Cross-reference deployment history to confirm whether HTTP 500 spikes started immediately after a version rollout.
4. Verify database health so an upstream 500 is not misclassified as a database outage.
5. Propose targeted remediation (clearing fault state or rolling back faulty code) for operator approval.
