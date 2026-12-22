# Synthetic Incident Report: API Latency Increase

Document type: synthetic historical incident report
Scenario: high_latency

## Impact
API p95 latency increased while the HTTP error rate remained close to baseline.

## Observed evidence
- CPU utilization increased during the affected period.
- Request volume was elevated.
- Database health remained normal.
- Deployment history showed no release near the start time.

## Root-cause analysis
The synthetic scenario represented application worker saturation under increased request concurrency. Database failure was not supported by the observed health evidence.

## Resolution considered
Review worker concurrency and request processing time. Scale only after confirming sustained resource saturation and checking downstream capacity.

## Lessons
Latency alone does not identify a root cause. Compare request volume, CPU, memory, dependency latency, and database metrics.
