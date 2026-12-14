from __future__ import annotations

from pathlib import Path

from app.rag import pipeline


class FakeEmbeddings:
    def embed_documents(self, texts):
        return [[float(index + 1), 0.0] for index, _ in enumerate(texts)]

    def embed_query(self, query):
        return [1.0, 0.0]


class FakeSplitter:
    def split_text(self, text):
        return [part.strip() for part in text.split("|") if part.strip()]


class FakeCollection:
    def __init__(self):
        self.items = {}

    def get(self, where=None, include=None):
        selected = {
            key: value
            for key, value in self.items.items()
            if not where or all(value["metadata"].get(k) == v for k, v in where.items())
        }
        return {
            "ids": list(selected),
            "metadatas": [item["metadata"] for item in selected.values()],
        }

    def delete(self, ids):
        for item_id in ids:
            self.items.pop(item_id, None)

    def upsert(self, ids, embeddings, documents, metadatas):
        for item_id, vector, document, metadata in zip(
            ids, embeddings, documents, metadatas
        ):
            self.items[item_id] = {
                "embedding": vector,
                "document": document,
                "metadata": metadata,
            }

    def count(self):
        return len(self.items)

    def query(self, query_embeddings, n_results, where, include):
        selected = list(self.items.items())
        if where:
            selected = [
                item for item in selected
                if all(item[1]["metadata"].get(k) == v for k, v in where.items())
            ]
        selected = selected[:n_results]
        return {
            "ids": [[key for key, _ in selected]],
            "documents": [[value["document"] for _, value in selected]],
            "metadatas": [[value["metadata"] for _, value in selected]],
            "distances": [[0.1 for _ in selected]],
        }


def test_ingestion_indexes_documents_and_skips_unchanged_files(tmp_path, monkeypatch):
    source = tmp_path / "knowledge_base"
    (source / "runbooks").mkdir(parents=True)
    document = source / "runbooks" / "database.md"
    document.write_text("connection pool exhaustion|database timeout", encoding="utf-8")

    collection = FakeCollection()
    monkeypatch.setattr(pipeline, "_get_collection", lambda: collection)
    monkeypatch.setattr(pipeline, "_get_embeddings", lambda: FakeEmbeddings())
    monkeypatch.setattr(pipeline, "_chunker", lambda: FakeSplitter())

    first = pipeline.ingest_directory(source)
    second = pipeline.ingest_directory(source)

    assert first["documents_indexed"] == 1
    assert first["chunks_indexed"] == 2
    assert first["documents_failed"] == 0
    assert second["documents_skipped"] == 1
    assert collection.count() == 2


def test_ingestion_replaces_chunks_when_document_changes(tmp_path, monkeypatch):
    source = tmp_path / "knowledge_base"
    source.mkdir()
    document = source / "runbook.txt"
    document.write_text("initial guidance", encoding="utf-8")

    collection = FakeCollection()
    monkeypatch.setattr(pipeline, "_get_collection", lambda: collection)
    monkeypatch.setattr(pipeline, "_get_embeddings", lambda: FakeEmbeddings())
    monkeypatch.setattr(pipeline, "_chunker", lambda: FakeSplitter())

    pipeline.ingest_directory(source)
    original_ids = set(collection.items)

    document.write_text("updated guidance|additional step", encoding="utf-8")
    result = pipeline.ingest_directory(source)

    assert result["documents_indexed"] == 1
    assert len(collection.items) == 2
    assert set(collection.items) != original_ids


def test_search_returns_source_metadata_and_similarity(monkeypatch):
    collection = FakeCollection()
    collection.upsert(
        ids=["chunk-1"],
        embeddings=[[1.0, 0.0]],
        documents=["Check database connection pool metrics."],
        metadatas=[{
            "document_id": "doc-1",
            "content_hash": "hash",
            "source": "runbooks/database.md",
            "title": "database",
            "category": "runbooks",
            "chunk_index": 0,
        }],
    )
    monkeypatch.setattr(pipeline, "_get_collection", lambda: collection)
    monkeypatch.setattr(pipeline, "_get_embeddings", lambda: FakeEmbeddings())

    matches = pipeline.search_knowledge("database connection failure")

    assert len(matches) == 1
    assert matches[0]["source"] == "runbooks/database.md"
    assert matches[0]["similarity"] == 0.9
    assert matches[0]["chunk_id"] == "chunk-1"


def test_search_validates_top_k():
    try:
        pipeline.search_knowledge("database failure", top_k=11)
    except ValueError as exc:
        assert "top_k" in str(exc)
    else:
        raise AssertionError("Expected invalid top_k to be rejected.")


def test_incident_query_is_bounded():
    query = pipeline.build_incident_query({"logs": "x" * 20_000})
    assert len(query) <= len("Find troubleshooting guidance, runbooks, and prior incident reports relevant to this application incident. Live diagnostic evidence:\n") + pipeline.MAX_QUERY_CHARS
    assert "Live diagnostic evidence" in query
