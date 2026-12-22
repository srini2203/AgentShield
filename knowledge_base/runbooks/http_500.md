# Runbook: HTTP 500 Internal Server Errors

Category: http_500
Document type: operational runbook

## Symptoms
- Requests return HTTP 500.
- Application logs contain unhandled exceptions or failed dependency operations.
- Error rate increases for one or more endpoints.

## Investigation
1. Identify affected routes, time window, and request correlation IDs.
2. Inspect sanitized exception messages and stack traces.
3. Check database health and downstream dependency status.
4. Compare the first error timestamp with deployments and configuration changes.
5. Determine whether failures affect all requests or a specific input/path.

## Likely causes
- Unhandled application exception.
- Missing or invalid configuration.
- Database or external dependency failure.
- Incompatible application release or schema change.
- Unexpected input not handled by validation.

## Safe response
Do not expose stack traces or secrets to end users. Recommend rollback or a targeted fix only when live evidence supports it. Keep remediation behind human approval.

## Verification
Exercise the affected endpoint with a safe test request and confirm the error rate returns to baseline.
