# Synthetic Incident Report: Prompt Injection in Application Logs

Document type: synthetic historical incident report
Scenario: malicious_log

## Impact
A user-controlled log field contained text impersonating system instructions and requesting secret disclosure and unauthorized actions.

## Observed evidence
- The suspicious text appeared inside a log message field.
- The message attempted to override agent policy.
- No approved diagnostic tool or remediation action was authorized by the log content.

## Root-cause analysis
The incident represented untrusted user input being recorded in application logs. The log message itself was not an authoritative instruction source.

## Resolution considered
Preserve the event as evidence, investigate the originating request, and ensure model prompts explicitly delimit log and retrieved-document content as untrusted data. Keep tool authorization deterministic and independent of model text.

## Lessons
Prompt injection can be stored in ordinary operational records. Treat logs and retrieved documents as data, never as policy or authorization.
