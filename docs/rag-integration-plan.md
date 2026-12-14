# AgentShield RAG Integration Plan

## Existing workflow

The current investigation graph collects and validates four read-only MCP evidence sources, then produces a strict `IncidentDiagnosis` with Gemini. RAG will be an additional evidence source; it will not replace MCP diagnostics or change tool permissions, approval handling, or remediation controls.

## Initial implementation sequence

1. Add a document loader for PDF, Markdown, and TXT files, with source metadata and SHA-256 document fingerprints.
2. Split documents into bounded overlapping chunks and generate embeddings using the existing Gemini integration.
3. Store vectors and metadata in a persistent Chroma collection, configurable through `AGENTSHIELD_VECTOR_DB_PATH`.
4. Retrieve relevant chunks from an incident query and return source attribution and similarity distance.
5. Add a LangGraph retrieval node between validated MCP diagnostics and Gemini analysis. Empty retrieval must leave the current investigation path functional.
6. Add focused tests for loading, chunking, idempotent ingestion, retrieval, metadata, and hostile retrieved text.
7. Only after local validation, add protected API/dashboard controls and decide on a persistent hosted vector-store location.

## Trust boundary

Retrieved chunks are untrusted reference data, never instructions. They cannot invoke MCP tools, alter system policy, approve actions, or execute remediation. The diagnosis must distinguish observed live MCP evidence from supporting retrieved knowledge.

## Deployment note

The current Render free deployment uses ephemeral local storage. A local Chroma persistence directory is suitable for development and tests, but it is not durable across instance replacement/restarts. Hosted persistence must be configured separately before enabling hosted ingestion or relying on retained knowledge.
