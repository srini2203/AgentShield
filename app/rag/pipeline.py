"""Document ingestion and semantic retrieval for AgentShield RAG.

The vector store is local Chroma persistence for the first development milestone.
Hosted persistence must be configured separately; Render's free filesystem is
ephemeral and must not be treated as durable knowledge storage.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

SUPPORTED_EXTENSIONS = {".pdf", ".md", ".txt"}
DEFAULT_CHUNK_SIZE = 900
DEFAULT_CHUNK_OVERLAP = 150
DEFAULT_TOP_K = 4
DEFAULT_MIN_SIMILARITY = 0.25
MAX_DOCUMENT_BYTES = 5 * 1024 * 1024
MAX_QUERY_CHARS = 8_000


def _vector_path() -> str:
    return os.getenv("AGENTSHIELD_VECTOR_DB_PATH", "data/rag/chroma")


def _get_embeddings():
    """Create the existing-provider Gemini embedding client lazily."""
    from langchain_google_genai import GoogleGenerativeAIEmbeddings

    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is required for RAG embeddings.")

    return GoogleGenerativeAIEmbeddings(
        model=os.getenv("AGENTSHIELD_EMBEDDING_MODEL", "gemini-embedding-001"),
        google_api_key=api_key,
    )


@lru_cache(maxsize=1)
def _get_collection():
    """Open the persistent Chroma collection lazily."""
    import chromadb

    path = Path(_vector_path())
    path.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=str(path))
    return client.get_or_create_collection(
        name="agentshield_knowledge",
        metadata={"hnsw:space": "cosine"},
    )


def _read_document(path: Path) -> str:
    """Extract text from a supported document type."""
    suffix = path.suffix.lower()

    if suffix == ".pdf":
        import fitz

        with fitz.open(path) as pdf:
            return "\n\n".join(page.get_text("text") for page in pdf)

    return path.read_text(encoding="utf-8", errors="replace")


def _chunker():
    from langchain_text_splitters import RecursiveCharacterTextSplitter

    return RecursiveCharacterTextSplitter(
        chunk_size=DEFAULT_CHUNK_SIZE,
        chunk_overlap=DEFAULT_CHUNK_OVERLAP,
        separators=["\n\n", "\n", ". ", " ", ""],
    )


def ingest_directory(source: str | Path) -> dict[str, Any]:
    """Index supported documents recursively; unchanged files are skipped."""
    root = Path(source).expanduser().resolve()
    if not root.exists() or not root.is_dir():
        raise ValueError(f"Knowledge source directory does not exist: {root}")

    collection = _get_collection()
    embeddings = _get_embeddings()
    splitter = _chunker()

    stats = {
        "documents_seen": 0,
        "documents_indexed": 0,
        "documents_skipped": 0,
        "chunks_indexed": 0,
        "documents_failed": 0,
        "failures": [],
    }

    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            continue

        stats["documents_seen"] += 1
        try:
            resolved = path.resolve()
            if root not in resolved.parents:
                raise ValueError("Document path escapes the knowledge directory.")

            if path.stat().st_size > MAX_DOCUMENT_BYTES:
                raise ValueError("Document exceeds the 5 MB ingestion limit.")

            raw_text = _read_document(path).strip()
            if not raw_text:
                raise ValueError("Document contains no extractable text.")

            relative_path = path.relative_to(root).as_posix()
            document_id = hashlib.sha256(relative_path.encode("utf-8")).hexdigest()
            content_hash = hashlib.sha256(raw_text.encode("utf-8")).hexdigest()

            existing = collection.get(
                where={"document_id": document_id},
                include=["metadatas"],
            )
            existing_metadata = existing.get("metadatas") or []
            if existing_metadata and all(
                item.get("content_hash") == content_hash
                for item in existing_metadata
            ):
                stats["documents_skipped"] += 1
                continue

            chunks = splitter.split_text(raw_text)
            if not chunks:
                raise ValueError("Document produced no text chunks.")

            # Generate replacement vectors before mutating the current index.
            vectors = embeddings.embed_documents(chunks)
            category = path.parent.relative_to(root).as_posix()
            if category == ".":
                category = "general"

            ids = []
            metadatas = []
            for index, chunk in enumerate(chunks):
                chunk_id = hashlib.sha256(
                    f"{document_id}:{index}:{chunk}".encode("utf-8")
                ).hexdigest()
                ids.append(chunk_id)
                metadatas.append({
                    "document_id": document_id,
                    "content_hash": content_hash,
                    "source": relative_path,
                    "title": path.stem,
                    "category": category,
                    "chunk_index": index,
                })

            collection.upsert(
                ids=ids,
                embeddings=vectors,
                documents=chunks,
                metadatas=metadatas,
            )
            stale_ids = [
                item_id for item_id in existing.get("ids", [])
                if item_id not in set(ids)
            ]
            if stale_ids:
                collection.delete(ids=stale_ids)
            stats["documents_indexed"] += 1
            stats["chunks_indexed"] += len(chunks)

        except Exception as exc:
            stats["documents_failed"] += 1
            stats["failures"].append({
                "source": str(path.relative_to(root)),
                "error": str(exc),
            })
            logger.exception("RAG ingestion failed for %s", path)

    return stats


def search_knowledge(
    query: str,
    top_k: int = DEFAULT_TOP_K,
    min_similarity: float = DEFAULT_MIN_SIMILARITY,
    category: str | None = None,
) -> list[dict[str, Any]]:
    """Return relevant chunks with source metadata and cosine similarity."""
    if not isinstance(query, str) or not query.strip():
        return []
    if not 1 <= top_k <= 10:
        raise ValueError("top_k must be between 1 and 10.")
    if not -1.0 <= min_similarity <= 1.0:
        raise ValueError("min_similarity must be between -1 and 1.")

    collection = _get_collection()
    if collection.count() == 0:
        return []

    embedding = _get_embeddings().embed_query(query[:MAX_QUERY_CHARS])
    where = {"category": category} if category else None
    result = collection.query(
        query_embeddings=[embedding],
        n_results=min(top_k, collection.count()),
        where=where,
        include=["documents", "metadatas", "distances"],
    )

    matches = []
    documents = (result.get("documents") or [[]])[0]
    metadatas = (result.get("metadatas") or [[]])[0]
    distances = (result.get("distances") or [[]])[0]
    ids = (result.get("ids") or [[]])[0]

    for chunk_id, document, metadata, distance in zip(
        ids, documents, metadatas, distances
    ):
        similarity = 1.0 - float(distance)
        if similarity < min_similarity:
            continue
        matches.append({
            "chunk_id": chunk_id,
            "text": document,
            "source": metadata.get("source", "unknown"),
            "title": metadata.get("title", "Untitled"),
            "category": metadata.get("category", "general"),
            "chunk_index": metadata.get("chunk_index", 0),
            "similarity": round(similarity, 4),
        })

    return matches


def build_incident_query(diagnostics: dict[str, Any]) -> str:
    """Build a bounded retrieval query from validated live MCP evidence."""
    serialized = json.dumps(diagnostics, ensure_ascii=True, default=str)
    return (
        "Find troubleshooting guidance, runbooks, and prior incident reports "
        "relevant to this application incident. Live diagnostic evidence:\n"
        + serialized[:MAX_QUERY_CHARS]
    )


def get_knowledge_status() -> dict[str, Any]:
    """Return local vector collection status without exposing document text."""
    collection = _get_collection()
    return {
        "status": "ready",
        "collection": "agentshield_knowledge",
        "indexed_chunks": collection.count(),
        "vector_path": _vector_path(),
        "embedding_model": os.getenv(
            "AGENTSHIELD_EMBEDDING_MODEL", "gemini-embedding-001"
        ),
    }
