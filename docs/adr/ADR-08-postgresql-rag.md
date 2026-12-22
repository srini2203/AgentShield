# ADR-08: PostgreSQL + pgvector Persistence with SQLite Compatibility

- **Status**: Accepted
- **Context**: Production platform workloads (gateway keys, usage, audit logs, evaluation history, and RAG vector embeddings) require PostgreSQL + `pgvector`, while local development and CI benefit from zero-dependency SQLite.
- **Decision**: Implement `platform_db/` using SQLAlchemy 2.x + Alembic with an `EmbeddingType` `TypeDecorator` that maps to `pgvector.sqlalchemy.Vector(384)` on PostgreSQL and JSON `Text` on SQLite.
- **Consequences**: Single ORM codebase runs identically against PostgreSQL+pgvector in Docker/production and SQLite in fast CI/local tests.
