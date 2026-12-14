# Synthetic Incident Report: Unhealthy Application Release

Document type: synthetic historical incident report
Scenario: bad_deployment

## Impact
The service failed readiness checks after a new application version was deployed.

## Observed evidence
- Deployment history showed a new version immediately before health-check failures.
- Application startup logs contained a dependency initialization error.
- The previous version had passed health checks.
- Database health remained normal.

## Root-cause analysis
The synthetic incident represented an incompatible dependency change that prevented the application from completing startup.

## Resolution considered
Compare dependency lock files and startup logs. Roll back to a known-good version only through an approved deployment process, then validate the dependency compatibility fix.

## Lessons
A temporal relationship with a deployment is useful evidence but should be corroborated by version and startup diagnostics.
