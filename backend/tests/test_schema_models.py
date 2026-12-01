"""Tests verifying foundational SQLAlchemy schema metadata and Alembic offline migration."""

import io
from pathlib import Path

from alembic.config import Config
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable

from alembic import command
from app.models import Base, CodeChunk, CodeRelationship


def test_expected_tables_registered() -> None:
    """All Phase 1 foundational tables are registered in SQLAlchemy metadata."""
    expected = {
        "repositories",
        "repository_files",
        "code_symbols",
        "code_relationships",
        "code_chunks",
        "chat_sessions",
        "chat_messages",
    }
    assert expected == set(Base.metadata.tables.keys())


def test_code_chunk_vector_dimension() -> None:
    """CodeChunk embedding column uses 768 dimensions for Jina v2 Base Code."""
    embedding_col = CodeChunk.__table__.c.embedding
    assert isinstance(embedding_col.type, Vector)
    assert embedding_col.type.dim == 768


def test_code_relationship_supports_graph_and_confidence() -> None:
    """CodeRelationship includes confidence_level and is_async columns."""
    columns = set(CodeRelationship.__table__.c.keys())
    assert {"source_symbol_id", "target_symbol_id", "confidence_level", "is_async"} <= columns


def test_postgresql_ddl_compiles_for_all_tables() -> None:
    """Every table compiles cleanly against the PostgreSQL dialect."""
    pg_dialect = postgresql.dialect()
    for table in Base.metadata.sorted_tables:
        ddl = str(CreateTable(table).compile(dialect=pg_dialect))
        assert f"CREATE TABLE {table.name}" in ddl


def test_alembic_offline_upgrade_sql(capsys) -> None:
    """Alembic offline migration generates valid PostgreSQL upgrade SQL."""
    backend_dir = Path(__file__).resolve().parents[1]
    buffer = io.StringIO()
    alembic_cfg = Config(str(backend_dir / "alembic.ini"), stdout=buffer)
    alembic_cfg.set_main_option("script_location", str(backend_dir / "alembic"))

    command.upgrade(alembic_cfg, "head", sql=True)

    sql_output = buffer.getvalue() or capsys.readouterr().out
    assert "CREATE EXTENSION IF NOT EXISTS vector" in sql_output
    assert "CREATE TABLE repositories" in sql_output
    assert "CREATE TABLE code_relationships" in sql_output
    assert "CREATE TABLE code_chunks" in sql_output
