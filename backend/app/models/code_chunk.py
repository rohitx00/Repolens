"""ORM model for RAG code chunks with pgvector embeddings and PostgreSQL FTS."""

from typing import TYPE_CHECKING
from uuid import UUID

from pgvector.sqlalchemy import Vector
from sqlalchemy import JSON, CheckConstraint, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.code_graph import CodeSymbol
    from app.models.repository import Repository, RepositoryFile

JINA_EMBEDDING_DIMENSION = 768
TSVECTOR_VARIANT = Text().with_variant(TSVECTOR(), "postgresql")


class CodeChunk(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Represents an indexed source-code or documentation chunk for hybrid RAG retrieval."""

    __tablename__ = "code_chunks"
    __table_args__ = (
        CheckConstraint(
            "chunk_type IN ('code', 'docstring', 'documentation', 'config')",
            name="valid_chunk_type",
        ),
        CheckConstraint("start_line >= 1 AND end_line >= start_line", name="valid_chunk_lines"),
        Index("ix_code_chunks_repo_file", "repository_id", "file_id"),
        Index(
            "ix_code_chunks_search_vector",
            "search_vector",
            postgresql_using="gin",
        ),
    )

    repository_id: Mapped[UUID] = mapped_column(
        ForeignKey("repositories.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    file_id: Mapped[UUID] = mapped_column(
        ForeignKey("repository_files.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    symbol_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("code_symbols.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    chunk_type: Mapped[str] = mapped_column(String(32), nullable=False, default="code")
    start_line: Mapped[int] = mapped_column(Integer, nullable=False)
    end_line: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    token_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    embedding: Mapped[list[float] | None] = mapped_column(
        Vector(JINA_EMBEDDING_DIMENSION).with_variant(JSON(), "sqlite"),
        nullable=True,
    )
    search_vector: Mapped[str | None] = mapped_column(TSVECTOR_VARIANT, nullable=True)

    repository: Mapped["Repository"] = relationship(back_populates="chunks")
    file: Mapped["RepositoryFile"] = relationship(back_populates="chunks")
    symbol: Mapped["CodeSymbol | None"] = relationship(back_populates="chunks")
