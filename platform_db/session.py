"""SQLAlchemy engine, connection pooling, session management, and health checks."""

from __future__ import annotations

from contextlib import contextmanager
import os
from pathlib import Path
import time
from typing import Any, Iterator, Optional

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker

from platform_db.models import Base

DEFAULT_PLATFORM_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "platform.db"


def resolve_platform_database_url(database_url: Optional[str] = None) -> str:
    """Resolve platform database URL from argument, environment, or local SQLite default."""
    if database_url:
        return database_url
    env_url = os.environ.get("PLATFORM_DATABASE_URL") or os.environ.get("DATABASE_URL")
    if env_url:
        return env_url
    DEFAULT_PLATFORM_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{DEFAULT_PLATFORM_DB_PATH.as_posix()}"


def create_platform_engine(database_url: Optional[str] = None) -> Engine:
    """Create a SQLAlchemy engine with pooling for PostgreSQL or safe defaults for SQLite."""
    url = resolve_platform_database_url(database_url)
    if url.startswith("sqlite"):
        return create_engine(
            url,
            connect_args={"check_same_thread": False, "timeout": 10.0},
            pool_pre_ping=True,
        )
    return create_engine(
        url,
        pool_size=10,
        max_overflow=20,
        pool_timeout=15,
        pool_pre_ping=True,
    )


def get_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Return a configured sessionmaker bound to the provided engine."""
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


@contextmanager
def session_scope(engine: Engine) -> Iterator[Session]:
    """Provide a transactional scope around a series of ORM operations."""
    factory = get_session_factory(engine)
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def _set_platform_search_path(dbapi_connection, _connection_record) -> None:
    """Keep every pooled PostgreSQL connection inside the platform schema."""
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("SET search_path TO agentshield_platform, public")
    finally:
        cursor.close()


def init_platform_db(database_url: Optional[str] = None, engine: Optional[Engine] = None) -> Engine:
    """Initialize the isolated PostgreSQL schema or local SQLite development schema."""
    eng = engine or create_platform_engine(database_url)
    if eng.dialect.name == "postgresql":
        if not event.contains(eng, "connect", _set_platform_search_path):
            event.listen(eng, "connect", _set_platform_search_path)
        # Create tables on the same connection after explicitly selecting the
        # platform schema. This avoids relying on pooled connection state while
        # SQLAlchemy performs its metadata existence checks and DDL.
        with eng.begin() as conn:
            conn.execute(text("CREATE SCHEMA IF NOT EXISTS agentshield_platform"))
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public"))
            conn.execute(text("SET search_path TO agentshield_platform, public"))
            Base.metadata.create_all(bind=conn)
    else:
        Base.metadata.create_all(bind=eng)
    return eng


def check_platform_db_health(engine: Engine) -> dict[str, Any]:
    """Run a lightweight connectivity and pgvector capability check."""
    started = time.perf_counter()
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            pgvector_enabled = False
            schema = "main" if engine.dialect.name == "sqlite" else "public"
            if engine.dialect.name == "postgresql":
                row = conn.execute(
                    text("SELECT 1 FROM pg_extension WHERE extname = 'vector'")
                ).fetchone()
                pgvector_enabled = row is not None
                schema_row = conn.execute(text("SELECT current_schema()")).fetchone()
                schema = str(schema_row[0]) if schema_row else "unknown"
        latency_ms = round((time.perf_counter() - started) * 1000.0, 3)
        return {
            "connected": True,
            "dialect": engine.dialect.name,
            "pgvector_enabled": pgvector_enabled,
            "schema": schema,
            "latency_ms": latency_ms,
        }
    except Exception as exc:
        latency_ms = round((time.perf_counter() - started) * 1000.0, 3)
        return {
            "connected": False,
            "dialect": engine.dialect.name,
            "pgvector_enabled": False,
            "latency_ms": latency_ms,
            "error": str(exc),
        }
