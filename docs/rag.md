# RAG Infrastructure (`rag/`)

## Pipeline

1. **Ingestion (`rag/service.py`)**: `RagService.ingest_document` normalizes text, computes a SHA-256 `content_hash`, and skips re-ingestion if unchanged (`status="unchanged"`). Modified documents increment `version` and replace chunks atomically.
2. **Chunking (`rag/chunker.py`)**: Splits documents into overlapping 500-character chunks on word/paragraph boundaries.
3. **Embeddings (`rag/embeddings.py`)**: Uses a deterministic 384-dimensional feature-hashed embedding generator (`LocalDeterministicEmbedder`) so ingestion and similarity search work reliably in local dev and CI without external API keys.
4. **Storage & Search (`platform_db/models.py`)**: Stores `RagDocument` and `RagChunk` in PostgreSQL (`pgvector` `Vector(384)` with cosine distance) or SQLite (JSON vector fallback with Python cosine similarity).
5. **Access Control**: `RagService.retrieve` enforces `allowed_categories` and records `AuditEvent`s for both allowed and denied queries.
6. **Bundled Runbooks (`rag/documents/`)**: 5 operational troubleshooting guides (database, latency, HTTP 500, deployment rollback, and untrusted log/infra diagnostics). These provide supporting procedures, not hardcoded scenario answers.
