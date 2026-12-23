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
    if raw_url.startswith("postgres://"):
        return "postgresql+psycopg://" + raw_url[len("postgres://") :]
    if raw_url.startswith("postgresql://"):
        return "postgresql+psycopg://" + raw_url[len("postgresql://") :]
    return raw_url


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
