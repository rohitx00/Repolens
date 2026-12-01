"""Database engine, session factory, and connectivity health checks."""

from collections.abc import Generator
from dataclasses import dataclass

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings


@dataclass(frozen=True)
class DatabaseHealth:
    """Result of probing database connectivity and pgvector availability."""

    connected: bool
    pgvector_enabled: bool
    error: str | None = None


def create_db_engine(database_url: str | None = None) -> Engine:
    """Create a SQLAlchemy engine configured for PostgreSQL."""
    settings = get_settings()
    url = database_url or settings.database_url
    return create_engine(
        url,
        pool_pre_ping=True,
        future=True,
    )


engine: Engine = create_db_engine()
SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_database_health(target_engine: Engine | None = None) -> DatabaseHealth:
    """Verify PostgreSQL connectivity and whether the pgvector extension is installed."""
    active_engine = target_engine or engine
    try:
        with active_engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            vector_row = conn.execute(
                text("SELECT EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'vector')")
            ).scalar()
            return DatabaseHealth(
                connected=True,
                pgvector_enabled=bool(vector_row),
            )
    except SQLAlchemyError as exc:
        return DatabaseHealth(
            connected=False,
            pgvector_enabled=False,
            error=str(exc),
        )
