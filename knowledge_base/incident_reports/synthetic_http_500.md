# Synthetic Incident Report: HTTP 500 Regression

Document type: synthetic historical incident report
Scenario: http_500

## Impact
A subset of API requests returned HTTP 500 after an application configuration change.

## Observed evidence
- Error logs showed an unhandled configuration lookup failure.
- Database health checks remained successful.
- The deployment record showed a configuration update shortly before the first error.
- Failures were limited to a route that consumed the changed setting.

## Root-cause analysis
The synthetic incident was caused by a required configuration value being absent from the new runtime configuration.

## Resolution considered
Validate required configuration at startup and restore the missing value through the approved secret/configuration process. Do not expose the value in logs.

## Lessons
Correlate error onset with configuration and deployment changes. A healthy database does not rule out application configuration faults.
