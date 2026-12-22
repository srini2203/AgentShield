# Synthetic Incident Report: Database Connection Pool Exhaustion

Document type: synthetic historical incident report
Scenario: database_failure

## Impact
The API intermittently returned database-related errors. Health checks showed that the database process was reachable, but new application requests could not obtain a connection.

## Observed evidence
- Application logs contained connection-pool checkout timeouts.
- Database health checks were intermittently successful.
- Active connection count approached the configured pool limit.
- No deployment occurred during the incident window.

## Root-cause analysis
The application connection pool was exhausted by long-running requests that held connections longer than expected. The evidence did not indicate a database network outage.

## Resolution considered
Inspect slow queries and connection lifecycle handling, then adjust pool sizing only after measuring database connection capacity. Any production change requires human approval.

## Lessons
A reachable database does not prove that the application can acquire a connection. Correlate pool metrics with request duration and database connection limits.
