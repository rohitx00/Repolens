"""Initial RepoLens PostgreSQL and pgvector schema.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-11-30 13:30:00
"""

from collections.abc import Sequence

import pgvector.sqlalchemy
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0001_initial_schema"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "repositories",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("owner", sa.String(length=255), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("full_name", sa.String(length=512), nullable=False),
        sa.Column("url", sa.String(length=1024), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("default_branch", sa.String(length=255), nullable=False),
        sa.Column("analyzed_commit_sha", sa.String(length=64), nullable=True),
        sa.Column("analysis_status", sa.String(length=32), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("primary_language", sa.String(length=100), nullable=True),
        sa.Column("total_files", sa.Integer(), nullable=False),
        sa.Column("total_size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("last_analyzed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "analysis_status IN ('pending', 'cloning', 'parsing', 'indexing', 'ready', 'failed')",
            name=op.f("ck_repositories_valid_analysis_status"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_repositories")),
        sa.UniqueConstraint("full_name", name=op.f("uq_repositories_full_name")),
        sa.UniqueConstraint("owner", "name", name="owner_name"),
    )
    op.create_index("ix_repositories_analysis_status", "repositories", ["analysis_status"])

    op.create_table(
        "repository_files",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("repository_id", sa.Uuid(), nullable=False),
        sa.Column("file_path", sa.String(length=1024), nullable=False),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("extension", sa.String(length=64), nullable=True),
        sa.Column("language", sa.String(length=100), nullable=True),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("line_count", sa.Integer(), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=True),
        sa.Column("is_ignored", sa.Boolean(), nullable=False),
        sa.Column("ignore_reason", sa.String(length=255), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["repository_id"],
            ["repositories.id"],
            name=op.f("fk_repository_files_repository_id_repositories"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_repository_files")),
        sa.UniqueConstraint("repository_id", "file_path", name="repo_file_path"),
    )
    op.create_index(
        op.f("ix_repository_files_repository_id"),
        "repository_files",
        ["repository_id"],
    )
    op.create_index(
        "ix_repository_files_repo_language",
        "repository_files",
        ["repository_id", "language"],
    )

    op.create_table(
        "code_symbols",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("repository_id", sa.Uuid(), nullable=False),
        sa.Column("file_id", sa.Uuid(), nullable=False),
        sa.Column("parent_symbol_id", sa.Uuid(), nullable=True),
        sa.Column("symbol_type", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("qualified_name", sa.String(length=1024), nullable=False),
        sa.Column("start_line", sa.Integer(), nullable=False),
        sa.Column("end_line", sa.Integer(), nullable=False),
        sa.Column("signature", sa.Text(), nullable=True),
        sa.Column("docstring", sa.Text(), nullable=True),
        sa.Column("is_exported", sa.Boolean(), nullable=False),
        sa.Column(
            "metadata_json",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "symbol_type IN ('file', 'module', 'class', 'function', 'method', "
            "'interface', 'endpoint', 'variable')",
            name=op.f("ck_code_symbols_valid_symbol_type"),
        ),
        sa.CheckConstraint(
            "start_line >= 1 AND end_line >= start_line",
            name=op.f("ck_code_symbols_valid_line_range"),
        ),
        sa.ForeignKeyConstraint(
            ["file_id"],
            ["repository_files.id"],
            name=op.f("fk_code_symbols_file_id_repository_files"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["parent_symbol_id"],
            ["code_symbols.id"],
            name=op.f("fk_code_symbols_parent_symbol_id_code_symbols"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["repository_id"],
            ["repositories.id"],
            name=op.f("fk_code_symbols_repository_id_repositories"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_code_symbols")),
    )
    op.create_index(op.f("ix_code_symbols_file_id"), "code_symbols", ["file_id"])
    op.create_index(
        op.f("ix_code_symbols_parent_symbol_id"), "code_symbols", ["parent_symbol_id"]
    )
    op.create_index(op.f("ix_code_symbols_repository_id"), "code_symbols", ["repository_id"])
    op.create_index(
        "ix_code_symbols_repo_qualified_name",
        "code_symbols",
        ["repository_id", "qualified_name"],
    )
    op.create_index("ix_code_symbols_repo_type", "code_symbols", ["repository_id", "symbol_type"])

    op.create_table(
        "code_relationships",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("repository_id", sa.Uuid(), nullable=False),
        sa.Column("source_symbol_id", sa.Uuid(), nullable=False),
        sa.Column("target_symbol_id", sa.Uuid(), nullable=False),
        sa.Column("relationship_type", sa.String(length=32), nullable=False),
        sa.Column("confidence_level", sa.String(length=32), nullable=False),
        sa.Column("is_async", sa.Boolean(), nullable=False),
        sa.Column("call_site_file_id", sa.Uuid(), nullable=True),
        sa.Column("call_site_line", sa.Integer(), nullable=True),
        sa.Column(
            "metadata_json",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "relationship_type IN ('imports', 'calls', 'inherits', 'implements', "
            "'awaits', 'routes_to', 'depends_on')",
            name=op.f("ck_code_relationships_valid_relationship_type"),
        ),
        sa.CheckConstraint(
            "confidence_level IN ('statically_confirmed', 'inferred')",
            name=op.f("ck_code_relationships_valid_confidence_level"),
        ),
        sa.ForeignKeyConstraint(
            ["call_site_file_id"],
            ["repository_files.id"],
            name=op.f("fk_code_relationships_call_site_file_id_repository_files"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["repository_id"],
            ["repositories.id"],
            name=op.f("fk_code_relationships_repository_id_repositories"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["source_symbol_id"],
            ["code_symbols.id"],
            name=op.f("fk_code_relationships_source_symbol_id_code_symbols"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["target_symbol_id"],
            ["code_symbols.id"],
            name=op.f("fk_code_relationships_target_symbol_id_code_symbols"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_code_relationships")),
    )
    op.create_index(
        "ix_code_relationships_repo_type",
        "code_relationships",
        ["repository_id", "relationship_type"],
    )
    op.create_index(
        op.f("ix_code_relationships_repository_id"),
        "code_relationships",
        ["repository_id"],
    )
    op.create_index(
        op.f("ix_code_relationships_source_symbol_id"),
        "code_relationships",
        ["source_symbol_id"],
    )
    op.create_index(
        "ix_code_relationships_source_target",
        "code_relationships",
        ["source_symbol_id", "target_symbol_id"],
    )
    op.create_index(
        op.f("ix_code_relationships_target_symbol_id"),
        "code_relationships",
        ["target_symbol_id"],
    )

    op.create_table(
        "code_chunks",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("repository_id", sa.Uuid(), nullable=False),
        sa.Column("file_id", sa.Uuid(), nullable=False),
        sa.Column("symbol_id", sa.Uuid(), nullable=True),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("chunk_type", sa.String(length=32), nullable=False),
        sa.Column("start_line", sa.Integer(), nullable=False),
        sa.Column("end_line", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("token_count", sa.Integer(), nullable=False),
        sa.Column("embedding", pgvector.sqlalchemy.vector.VECTOR(dim=768), nullable=True),
        sa.Column(
            "search_vector",
            sa.Text().with_variant(postgresql.TSVECTOR(), "postgresql"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "chunk_type IN ('code', 'docstring', 'documentation', 'config')",
            name=op.f("ck_code_chunks_valid_chunk_type"),
        ),
        sa.CheckConstraint(
            "start_line >= 1 AND end_line >= start_line",
            name=op.f("ck_code_chunks_valid_chunk_lines"),
        ),
        sa.ForeignKeyConstraint(
            ["file_id"],
            ["repository_files.id"],
            name=op.f("fk_code_chunks_file_id_repository_files"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["repository_id"],
            ["repositories.id"],
            name=op.f("fk_code_chunks_repository_id_repositories"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["symbol_id"],
            ["code_symbols.id"],
            name=op.f("fk_code_chunks_symbol_id_code_symbols"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_code_chunks")),
    )
    op.create_index(op.f("ix_code_chunks_file_id"), "code_chunks", ["file_id"])
    op.create_index("ix_code_chunks_repo_file", "code_chunks", ["repository_id", "file_id"])
    op.create_index(op.f("ix_code_chunks_repository_id"), "code_chunks", ["repository_id"])
    op.create_index(
        "ix_code_chunks_search_vector",
        "code_chunks",
        ["search_vector"],
        postgresql_using="gin",
    )
    op.create_index(op.f("ix_code_chunks_symbol_id"), "code_chunks", ["symbol_id"])

    op.create_table(
        "chat_sessions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("repository_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["repository_id"],
            ["repositories.id"],
            name=op.f("fk_chat_sessions_repository_id_repositories"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_chat_sessions")),
    )
    op.create_index(op.f("ix_chat_sessions_repository_id"), "chat_sessions", ["repository_id"])

    op.create_table(
        "chat_messages",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column(
            "citations",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "role IN ('user', 'assistant')",
            name=op.f("ck_chat_messages_valid_chat_role"),
        ),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["chat_sessions.id"],
            name=op.f("fk_chat_messages_session_id_chat_sessions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_chat_messages")),
    )
    op.create_index(op.f("ix_chat_messages_session_id"), "chat_messages", ["session_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_chat_messages_session_id"), table_name="chat_messages")
    op.drop_table("chat_messages")

    op.drop_index(op.f("ix_chat_sessions_repository_id"), table_name="chat_sessions")
    op.drop_table("chat_sessions")

    op.drop_index(op.f("ix_code_chunks_symbol_id"), table_name="code_chunks")
    op.drop_index(
        "ix_code_chunks_search_vector",
        table_name="code_chunks",
        postgresql_using="gin",
    )
    op.drop_index(op.f("ix_code_chunks_repository_id"), table_name="code_chunks")
    op.drop_index("ix_code_chunks_repo_file", table_name="code_chunks")
    op.drop_index(op.f("ix_code_chunks_file_id"), table_name="code_chunks")
    op.drop_table("code_chunks")

    op.drop_index(
        op.f("ix_code_relationships_target_symbol_id"),
        table_name="code_relationships",
    )
    op.drop_index("ix_code_relationships_source_target", table_name="code_relationships")
    op.drop_index(
        op.f("ix_code_relationships_source_symbol_id"),
        table_name="code_relationships",
    )
    op.drop_index(op.f("ix_code_relationships_repository_id"), table_name="code_relationships")
    op.drop_index("ix_code_relationships_repo_type", table_name="code_relationships")
    op.drop_table("code_relationships")

    op.drop_index("ix_code_symbols_repo_type", table_name="code_symbols")
    op.drop_index("ix_code_symbols_repo_qualified_name", table_name="code_symbols")
    op.drop_index(op.f("ix_code_symbols_repository_id"), table_name="code_symbols")
    op.drop_index(op.f("ix_code_symbols_parent_symbol_id"), table_name="code_symbols")
    op.drop_index(op.f("ix_code_symbols_file_id"), table_name="code_symbols")
    op.drop_table("code_symbols")

    op.drop_index("ix_repository_files_repo_language", table_name="repository_files")
    op.drop_index(op.f("ix_repository_files_repository_id"), table_name="repository_files")
    op.drop_table("repository_files")

    op.drop_index("ix_repositories_analysis_status", table_name="repositories")
    op.drop_table("repositories")
