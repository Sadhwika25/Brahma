"""Database engine, session factory, and transaction-local PostgreSQL RLS context helper.

Automatically normalizes `postgres://` and `postgresql://` (as emitted by Neon/Render)
to `postgresql+psycopg://` (psycopg3) so no manual URL rewriting is required.
"""

from __future__ import annotations

from collections.abc import Generator
from uuid import UUID

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings


def _normalize_db_url(raw_url: str) -> str:
    url = raw_url.strip()
    if url.startswith("DATABASE_URL="):
        url = url[len("DATABASE_URL=") :].strip()
    if len(url) >= 2 and url[0] == url[-1] and url[0] in ('"', "'"):
        url = url[1:-1].strip()
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://") :]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://") :]
    return url


_settings = get_settings()
_db_url = _normalize_db_url(_settings.database_url)
_is_sqlite = _db_url.startswith("sqlite")

connect_args = {"check_same_thread": False} if _is_sqlite else {}
engine_kwargs: dict = {"future": True, "pool_pre_ping": True, "connect_args": connect_args}
if not _is_sqlite:
    engine_kwargs["pool_recycle"] = 300  # Best practice for Neon serverless Postgres

engine = create_engine(_db_url, **engine_kwargs)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def set_tenant_context(session: Session, workspace_id: str) -> None:
    """Apply transaction-local PostgreSQL RLS workspace context."""
    validated = str(UUID(workspace_id))
    dialect = session.bind.dialect.name if session.bind is not None else ""
    if dialect == "postgresql":
        session.execute(
            text("SELECT set_config('app.workspace_id', :ws_id, true)"),
            {"ws_id": validated},
        )


def get_db() -> Generator[Session, None, None]:
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
