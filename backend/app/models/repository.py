"""ORM models for analyzed GitHub repositories and their source files."""

from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.chat import ChatSession
    from app.models.code_chunk import CodeChunk
    from app.models.code_graph import CodeRelationship, CodeSymbol

ANALYSIS_STATUS_VALUES = (
    "pending",
    "cloning",
    "parsing",
    "indexing",
    "ready",
    "failed",
)


class Repository(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Represents a submitted GitHub repository and its analysis lifecycle."""

    __tablename__ = "repositories"
    __table_args__ = (
        UniqueConstraint("owner", "name", name="owner_name"),
        CheckConstraint(
            "analysis_status IN ('pending', 'cloning', 'parsing', 'indexing', 'ready', 'failed')",
            name="valid_analysis_status",
        ),
        Index("ix_repositories_analysis_status", "analysis_status"),
    )

    owner: Mapped[str] = mapped_column(String(255), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(512), nullable=False, unique=True)
    url: Mapped[str] = mapped_column(String(1024), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    default_branch: Mapped[str] = mapped_column(String(255), nullable=False, default="main")
    analyzed_commit_sha: Mapped[str | None] = mapped_column(String(64), nullable=True)
    analysis_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    primary_language: Mapped[str | None] = mapped_column(String(100), nullable=True)
    total_files: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    last_analyzed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    files: Mapped[list["RepositoryFile"]] = relationship(
        back_populates="repository",
        cascade="all, delete-orphan",
    )
    symbols: Mapped[list["CodeSymbol"]] = relationship(
        back_populates="repository",
        cascade="all, delete-orphan",
    )
    relationships: Mapped[list["CodeRelationship"]] = relationship(
        back_populates="repository",
        cascade="all, delete-orphan",
    )
    chunks: Mapped[list["CodeChunk"]] = relationship(
        back_populates="repository",
        cascade="all, delete-orphan",
    )
    chat_sessions: Mapped[list["ChatSession"]] = relationship(
        back_populates="repository",
        cascade="all, delete-orphan",
    )


class RepositoryFile(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Represents a discovered file inside an analyzed repository."""

    __tablename__ = "repository_files"
    __table_args__ = (
        UniqueConstraint("repository_id", "file_path", name="repo_file_path"),
        Index("ix_repository_files_repo_language", "repository_id", "language"),
    )

    repository_id: Mapped[UUID] = mapped_column(
        ForeignKey("repositories.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    file_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    extension: Mapped[str | None] = mapped_column(String(64), nullable=True)
    language: Mapped[str | None] = mapped_column(String(100), nullable=True)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    line_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_ignored: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    ignore_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)

    repository: Mapped["Repository"] = relationship(back_populates="files")
    symbols: Mapped[list["CodeSymbol"]] = relationship(
        back_populates="file",
        cascade="all, delete-orphan",
    )
    chunks: Mapped[list["CodeChunk"]] = relationship(
        back_populates="file",
        cascade="all, delete-orphan",
    )
