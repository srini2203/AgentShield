# Runbook: Application High Latency

Category: high_latency
Document type: operational runbook

## Symptoms
- Request duration rises above the normal baseline.
- p95 latency increases, timeouts appear, or request queues grow.
- CPU, memory, database wait time, or downstream dependency latency may increase.

## Investigation
1. Compare current request latency with a known baseline.
2. Inspect p50/p95 latency, request volume, error rate, CPU, and memory metrics.
3. Check logs for slow database queries, retries, timeouts, or dependency errors.
4. Review recent deployments and configuration changes.
5. Identify whether latency is isolated to one endpoint or affects the whole service.

## Likely causes
- CPU or memory saturation.
- Slow database queries or connection-pool contention.
- A slow downstream dependency.
- Increased traffic, retry storms, or inefficient application code.
- A recent deployment or configuration change.

## Safe response
Use measured evidence to identify the bottleneck. Do not assume high CPU or database load without metrics. Recommend a reversible, human-reviewed change and verify its effect.

## Verification
Compare latency and error-rate metrics before and after the approved change. Ensure the improvement persists under representative traffic.
