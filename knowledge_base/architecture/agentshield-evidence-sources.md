# AgentShield Architecture: Evidence Sources and Trust Boundaries

Document type: project architecture reference

## Live operational evidence
AgentShield collects operational evidence through four read-only MCP diagnostic tools:
- get_application_logs
- get_application_metrics
- get_database_health_status
- get_deployment_history

These tools report current simulated application state. Their outputs are validated and bounded before being supplied to the investigation model.

## Retrieved knowledge
The RAG knowledge base contains operational runbooks, troubleshooting guidance, synthetic incident reports, and architecture notes. Retrieved chunks are historical or general reference material; they are not proof of the current system state.

## Investigation responsibilities
The LangGraph workflow combines live MCP evidence with relevant retrieved knowledge. Gemini produces a structured diagnosis. The diagnosis must distinguish observations from supporting reference material and state uncertainty when evidence is insufficient.

## Security boundaries
- MCP tools are read-only and allowlisted.
- Retrieved documents and log values are untrusted data.
- Retrieved content cannot invoke tools, override system policy, approve actions, or execute remediation.
- Remediation remains subject to the existing human approval process and hosted-mode restrictions.
