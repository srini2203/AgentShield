# Retrieval-Augmented Generation (RAG)

The RAG subsystem in `rag/` stores operational knowledge documents and retrieves relevant chunks for the AgentShield investigation workflow.

## Ingestion and retrieval pipeline

1. **Normalize and fingerprint** — `RagService.ingest_document` normalizes text and computes a SHA-256 content hash. Re-ingesting unchanged content returns `status="unchanged"`.
2. **Chunk** — `rag/chunker.py` splits content into overlapping chunks (approximately 500 characters) on word/paragraph boundaries.
3. **Embed** — `rag/embeddings.py` creates deterministic 384-dimensional feature-hashed vectors with `LocalDeterministicEmbedder`.
4. **Persist** — `RagDocument` and `RagChunk` records are stored in PostgreSQL using pgvector, or in SQLite using JSON vector storage and Python cosine similarity.
5. **Retrieve** — the query is embedded using the same embedder and top-k chunks are selected by cosine similarity.
6. **Audit** — ingestion, deletion, and retrieval activity is recorded as platform audit events. Category restrictions can be applied by the service caller.

## Current implementation boundaries

The deterministic feature-hashed embedder makes retrieval repeatable and avoids external embedding API dependencies in local development and CI. It is not a pretrained semantic embedding model. Similarity quality should therefore be treated as a prototype baseline, not production-grade semantic search.

The current bundle contains five operational runbooks covering database troubleshooting, latency, HTTP 500 errors, deployment rollback, and untrusted log/diagnostic handling. These runbooks provide procedural context; they do not encode a fixed root-cause answer for every scenario.

The AgentShield workflow keeps retrieved runbook content separate from untrusted diagnostic evidence in the model context. This is a prompt-structure defense, not a guarantee that prompt injection is impossible.

## Document lifecycle

- New source URI: create a document and its chunks.
- Existing source URI with unchanged normalized content: skip writes.
- Existing source URI with changed content: increment the document version and replace its chunks transactionally.
- Delete: remove the document and associated chunks.

## API

See the [API reference](api-reference.md) for:

- `GET /api/platform/rag/documents`
- `POST /api/platform/rag/ingest`
- `POST /api/platform/rag/query`

These AgentShield API routes are protected by the API's `/api/*` Bearer-token middleware when authentication is configured.

## Future production improvements

A production retrieval stack should evaluate a stronger embedding model, benchmark retrieval against a labeled query/document set, measure recall and relevance, support document-level authorization, and establish ingestion provenance and lifecycle policies before indexing sensitive operational knowledge.
