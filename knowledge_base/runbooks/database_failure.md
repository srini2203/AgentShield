# Runbook: PostgreSQL Database Connection Failure

Category: database_failure
Document type: operational runbook

## Symptoms
- Application logs show connection timeouts, refused connections, authentication failures, or pool checkout timeouts.
- Database health checks fail or exceed their expected duration.
- Requests that require database access return errors.

## Investigation
1. Check the current database health result and timestamp.
2. Inspect application logs for the exact driver error and affected host/port (redact credentials).
3. Check whether the database endpoint resolves and whether the application network can reach it.
4. Review connection-pool usage, maximum connections, idle connections, and recent deployment changes.
5. Compare the failure start time with database maintenance or configuration changes.

## Likely causes
- Incorrect endpoint, port, database name, or credentials.
- Network rules or routing prevent the application from reaching the database.
- Connection pool exhaustion or database connection limit reached.
- Database restart, failover, or maintenance event.

## Safe response
- Confirm the cause using live diagnostics before changing configuration.
- Do not print passwords, connection strings, or secret environment variables.
- Recommend checking network policy, credentials through the approved secret manager, and pool sizing.
- Any change must follow the application's human approval process.

## Verification
Repeat the database health check and a safe application read operation. Confirm error rates return to baseline.
