"""Database engine, session factory, and transaction-local PostgreSQL RLS context helper."""

from __future__ import annotations

from collections.abc import Generator
from uuid import UUID

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

_settings = get_settings()
connect_args = {"check_same_thread": False} if _settings.database_url.startswith("sqlite") else {}
engine = create_engine(_settings.database_url, future=True, pool_pre_ping=True, connect_args=connect_args)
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
