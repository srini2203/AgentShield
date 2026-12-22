# Deployment Verification & Rollback Procedure

## Scope
Procedures for verifying release health and executing safe rollbacks when a deployment degrades service stability.

## Diagnostic Checklist
1. Inspect chronological deployment history (`GET /api/deployments`) for recent version changes and `status: unhealthy` markers.
2. Compare `config_summary` between the active version and the last known healthy baseline (`1.0.0`).
3. Look for broken configuration values such as `pool_size=0`, `timeout_ms=50`, or missing environment variables.
4. Confirm whether `CRITICAL` deployment logs coincide with the rollout timestamp.
5. Recommend a human-approved rollback to the last verified healthy version; never execute unapproved rollbacks automatically.
