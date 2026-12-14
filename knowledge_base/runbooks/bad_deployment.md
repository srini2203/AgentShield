# Runbook: Failed or Unhealthy Deployment

Category: bad_deployment
Document type: operational runbook

## Symptoms
- Health checks fail after a release.
- Error rate or latency rises immediately after deployment.
- New application version behaves differently from the previous healthy version.

## Investigation
1. Record the deployed version and deployment timestamp.
2. Review deployment status, release notes, and configuration changes.
3. Compare errors and health checks before and after the release.
4. Check dependency compatibility, database migrations, and required environment configuration.
5. Determine whether the issue is isolated to the new version.

## Likely causes
- Application regression.
- Missing or incorrect environment configuration.
- Incompatible dependency or runtime version.
- Failed or incompatible database migration.
- Incorrect health-check path or startup command.

## Safe response
Prefer a known-good rollback when evidence links the failure to the release. Validate compatibility and obtain human approval before changing production state.

## Verification
Confirm the expected version is active, health checks pass, and error/latency metrics return to baseline.
