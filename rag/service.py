"""RAG document ingestion, deduplication, access-controlled retrieval, and seeding."""

from __future__ import annotations

import hashlib
from pathlib import Path
import time
from typing import Any, Optional
import uuid

from sqlalchemy import Engine, select

from gateway.auth import record_audit_event
from platform_db.models import RagChunk, RagDocument
from platform_db.session import session_scope
from rag.chunker import chunk_text, normalize_text
from rag.embeddings import LocalDeterministicEmbedder, cosine_similarity
from telemetry.metrics import (
    RAG_RETRIEVAL_DURATION_SECONDS,
    RAG_RETRIEVAL_FAILURES_TOTAL,
    RAG_RETRIEVED_CHUNKS_COUNT,
)
from telemetry.otel import current_trace_id_hex, get_tracer


class RagService:
    """PostgreSQL+pgvector (and SQLite-compatible) RAG pipeline."""

    def __init__(
        self,
        engine: Engine,
        *,
        embedder: Optional[LocalDeterministicEmbedder] = None,
    ) -> None:
        self.engine = engine
        self.embedder = embedder or LocalDeterministicEmbedder()

    def ingest_document(
        self,
        *,
        source_uri: str,
        title: str,
        category: str,
        content: str,
        metadata: Optional[dict[str, Any]] = None,
        actor: str = "system",
    ) -> dict[str, Any]:
        """Ingest or update a document, deduplicating unchanged content via SHA-256."""
        normalized = normalize_text(content)
        content_hash = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
        chunks = chunk_text(normalized)
        if not chunks:
            raise ValueError("Cannot ingest empty document content.")

        with session_scope(self.engine) as session:
            existing = session.scalar(
                select(RagDocument).where(RagDocument.source_uri == source_uri)
            )
            if existing is not None and existing.content_hash == content_hash:
                return {
                    "document_id": existing.id,
                    "source_uri": source_uri,
                    "status": "unchanged",
                    "version": existing.version,
                    "chunk_count": len(chunks),
                }

            if existing is not None:
                existing.title = title
                existing.category = category
                existing.content_hash = content_hash
                existing.metadata_json = metadata or {}
                existing.version += 1
                existing.chunks.clear()
                session.flush()
                doc = existing
                status = "updated"
            else:
                doc = RagDocument(
                    id=f"doc_{uuid.uuid4().hex[:12]}",
                    source_uri=source_uri,
                    title=title,
                    category=category,
                    content_hash=content_hash,
                    metadata_json=metadata or {},
                    version=1,
                )
                session.add(doc)
                session.flush()
                status = "created"

            for idx, piece in enumerate(chunks):
                session.add(
                    RagChunk(
                        id=f"chk_{uuid.uuid4().hex[:12]}",
                        document_id=doc.id,
                        chunk_index=idx,
                        content=piece,
                        metadata_json={
                            **(metadata or {}),
                            "source_uri": source_uri,
                            "title": title,
                            "category": category,
                        },
                        embedding=self.embedder.embed(piece),
                    )
                )

            doc_id = doc.id
            version = doc.version

        record_audit_event(
            self.engine,
            actor=actor,
            event_type="rag_ingest",
            resource=source_uri,
            action=status,
            decision="allowed",
            details={"category": category, "version": version, "chunks": len(chunks)},
        )
        return {
            "document_id": doc_id,
            "source_uri": source_uri,
            "status": status,
            "version": version,
            "chunk_count": len(chunks),
        }

    def delete_document(self, source_uri: str, *, actor: str = "system") -> bool:
        """Delete a document and its chunks by source_uri."""
        with session_scope(self.engine) as session:
            doc = session.scalar(select(RagDocument).where(RagDocument.source_uri == source_uri))
            if doc is None:
                return False
            session.delete(doc)

        record_audit_event(
            self.engine,
            actor=actor,
            event_type="rag_delete",
            resource=source_uri,
            action="delete",
            decision="allowed",
        )
        return True

    def list_documents(self) -> list[dict[str, Any]]:
        """List ingested operational knowledge documents."""
        with session_scope(self.engine) as session:
            docs = session.scalars(select(RagDocument).order_by(RagDocument.title.asc())).all()
            return [
                {
                    "id": d.id,
                    "source_uri": d.source_uri,
                    "title": d.title,
                    "category": d.category,
                    "version": d.version,
                    "content_hash": d.content_hash[:12],
                    "updated_at": d.updated_at.isoformat(),
                }
                for d in docs
            ]

    def retrieve(
        self,
        query: str,
        *,
        top_k: int = 3,
        category: Optional[str] = None,
        allowed_categories: Optional[set[str]] = None,
        actor: str = "agent",
    ) -> list[dict[str, Any]]:
        """Retrieve top-k relevant operational runbook chunks with access control."""
        tracer = get_tracer("agentshield.rag")
        backend = self.engine.dialect.name
        started = time.perf_counter()

        with tracer.start_as_current_span("rag.retrieve") as span:
            trace_id = current_trace_id_hex()
            span.set_attribute("rag.backend", backend)
            span.set_attribute("rag.top_k", top_k)

            if allowed_categories is not None and category is not None and category not in allowed_categories:
                record_audit_event(
                    self.engine,
                    actor=actor,
                    event_type="rag_retrieve",
                    resource=category,
                    action="query",
                    decision="denied",
                    details={"reason": "category_not_allowed"},
                    trace_id=trace_id,
                )
                raise PermissionError(f"Access denied to RAG category '{category}'.")

            try:
                query_vec = self.embedder.embed(query)
                results: list[dict[str, Any]] = []

                with session_scope(self.engine) as session:
                    if backend == "postgresql":
                        distance_expr = RagChunk.embedding.cosine_distance(query_vec)
                        stmt = (
                            select(RagChunk, RagDocument, distance_expr.label("distance"))
                            .join(RagDocument, RagChunk.document_id == RagDocument.id)
                        )
                        if category:
                            stmt = stmt.where(RagDocument.category == category)
                        elif allowed_categories is not None:
                            stmt = stmt.where(RagDocument.category.in_(list(allowed_categories)))
                        stmt = stmt.order_by(distance_expr).limit(top_k)
                        rows = session.execute(stmt).all()
                        for chunk, doc, dist in rows:
                            results.append(
                                {
                                    "chunk_id": chunk.id,
                                    "document_id": doc.id,
                                    "source_uri": doc.source_uri,
                                    "title": doc.title,
                                    "category": doc.category,
                                    "score": round(max(0.0, 1.0 - float(dist)), 4),
                                    "content": chunk.content,
                                }
                            )
                    else:
                        stmt = select(RagChunk, RagDocument).join(
                            RagDocument, RagChunk.document_id == RagDocument.id
                        )
                        if category:
                            stmt = stmt.where(RagDocument.category == category)
                        elif allowed_categories is not None:
                            stmt = stmt.where(RagDocument.category.in_(list(allowed_categories)))
                        rows = session.execute(stmt).all()
                        scored: list[tuple[float, RagChunk, RagDocument]] = []
                        for chunk, doc in rows:
                            sim = cosine_similarity(query_vec, chunk.embedding)
                            scored.append((sim, chunk, doc))
                        scored.sort(key=lambda item: item[0], reverse=True)
                        for sim, chunk, doc in scored[:top_k]:
                            results.append(
                                {
                                    "chunk_id": chunk.id,
                                    "document_id": doc.id,
                                    "source_uri": doc.source_uri,
                                    "title": doc.title,
                                    "category": doc.category,
                                    "score": round(float(sim), 4),
                                    "content": chunk.content,
                                }
                            )

                duration = time.perf_counter() - started
                RAG_RETRIEVAL_DURATION_SECONDS.labels(backend=backend).observe(duration)
                RAG_RETRIEVED_CHUNKS_COUNT.observe(len(results))
                record_audit_event(
                    self.engine,
                    actor=actor,
                    event_type="rag_retrieve",
                    resource=category or "all",
                    action="query",
                    decision="allowed",
                    details={"chunks_returned": len(results)},
                    trace_id=trace_id,
                )
                return results
            except Exception:
                RAG_RETRIEVAL_FAILURES_TOTAL.labels(backend=backend).inc()
                raise


RUNBOOKS_DIR = Path(__file__).resolve().parent / "documents"

_RUNBOOK_METADATA: dict[str, tuple[str, str]] = {
    "database_troubleshooting.md": ("Database Incident Troubleshooting Guide", "database"),
    "latency_diagnostics.md": ("API Latency & Connection Pool Runbook", "performance"),
    "http_500_runbook.md": ("HTTP 500 Internal Server Error Runbook", "application"),
    "deployment_rollback_guide.md": ("Deployment Verification & Rollback Procedure", "deployment"),
    "log_injection_and_infra_diagnostics.md": (
        "Infrastructure Diagnostics & Untrusted Log Handling",
        "security",
    ),
}


def seed_default_runbooks(engine: Engine) -> list[dict[str, Any]]:
    """Ingest bundled operational runbooks idempotently into the RAG store."""
    service = RagService(engine)
    outcomes: list[dict[str, Any]] = []
    if not RUNBOOKS_DIR.exists():
        return outcomes
    for path in sorted(RUNBOOKS_DIR.glob("*.md")):
        title, category = _RUNBOOK_METADATA.get(
            path.name, (path.stem.replace("_", " ").title(), "operations")
        )
        content = path.read_text(encoding="utf-8")
        outcomes.append(
            service.ingest_document(
                source_uri=f"runbooks/{path.name}",
                title=title,
                category=category,
                content=content,
                metadata={"filename": path.name},
                actor="system_seed",
            )
        )
    return outcomes
