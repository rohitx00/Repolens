"""ORM models for static code symbols and directed graph relationships."""

from typing import TYPE_CHECKING, Any
from uuid import UUID

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.code_chunk import CodeChunk
    from app.models.repository import Repository, RepositoryFile

JSON_VARIANT = JSON().with_variant(JSONB(), "postgresql")


class CodeSymbol(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Represents a structural code entity (file, module, class, function, method, endpoint)."""

    __tablename__ = "code_symbols"
    __table_args__ = (
        CheckConstraint(
            "symbol_type IN ('file', 'module', 'class', 'function', 'method', "
            "'interface', 'endpoint', 'variable')",
            name="valid_symbol_type",
        ),
        CheckConstraint("start_line >= 1 AND end_line >= start_line", name="valid_line_range"),
        Index("ix_code_symbols_repo_type", "repository_id", "symbol_type"),
        Index("ix_code_symbols_repo_qualified_name", "repository_id", "qualified_name"),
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
    parent_symbol_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("code_symbols.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    symbol_type: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    qualified_name: Mapped[str] = mapped_column(String(1024), nullable=False)
    start_line: Mapped[int] = mapped_column(Integer, nullable=False)
    end_line: Mapped[int] = mapped_column(Integer, nullable=False)
    signature: Mapped[str | None] = mapped_column(Text, nullable=True)
    docstring: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_exported: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    metadata_json: Mapped[dict[str, Any] | None] = mapped_column(JSON_VARIANT, nullable=True)

    repository: Mapped["Repository"] = relationship(back_populates="symbols")
    file: Mapped["RepositoryFile"] = relationship(back_populates="symbols")
    parent_symbol: Mapped["CodeSymbol | None"] = relationship(
        remote_side="CodeSymbol.id",
        back_populates="child_symbols",
    )
    child_symbols: Mapped[list["CodeSymbol"]] = relationship(
        back_populates="parent_symbol",
        cascade="all, delete-orphan",
    )
    outgoing_relationships: Mapped[list["CodeRelationship"]] = relationship(
        foreign_keys="CodeRelationship.source_symbol_id",
        back_populates="source_symbol",
        cascade="all, delete-orphan",
    )
    incoming_relationships: Mapped[list["CodeRelationship"]] = relationship(
        foreign_keys="CodeRelationship.target_symbol_id",
        back_populates="target_symbol",
        cascade="all, delete-orphan",
    )
    chunks: Mapped[list["CodeChunk"]] = relationship(back_populates="symbol")


class CodeRelationship(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Directed graph edge between two code symbols.

    Supports multi-caller graphs, shared callees, async edges, and explicit
    distinction between statically confirmed and inferred relationships.
    """

    __tablename__ = "code_relationships"
    __table_args__ = (
        CheckConstraint(
            "relationship_type IN ('imports', 'calls', 'inherits', 'implements', "
            "'awaits', 'routes_to', 'depends_on')",
            name="valid_relationship_type",
        ),
        CheckConstraint(
            "confidence_level IN ('statically_confirmed', 'inferred')",
            name="valid_confidence_level",
        ),
        Index("ix_code_relationships_repo_type", "repository_id", "relationship_type"),
        Index("ix_code_relationships_source_target", "source_symbol_id", "target_symbol_id"),
    )

    repository_id: Mapped[UUID] = mapped_column(
        ForeignKey("repositories.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source_symbol_id: Mapped[UUID] = mapped_column(
        ForeignKey("code_symbols.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    target_symbol_id: Mapped[UUID] = mapped_column(
        ForeignKey("code_symbols.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    relationship_type: Mapped[str] = mapped_column(String(32), nullable=False)
    confidence_level: Mapped[str] = mapped_column(
        String(32), nullable=False, default="statically_confirmed"
    )
    is_async: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    call_site_file_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("repository_files.id", ondelete="SET NULL"),
        nullable=True,
    )
    call_site_line: Mapped[int | None] = mapped_column(Integer, nullable=True)
    metadata_json: Mapped[dict[str, Any] | None] = mapped_column(JSON_VARIANT, nullable=True)

    repository: Mapped["Repository"] = relationship(back_populates="relationships")
    source_symbol: Mapped["CodeSymbol"] = relationship(
        foreign_keys=[source_symbol_id],
        back_populates="outgoing_relationships",
    )
    target_symbol: Mapped["CodeSymbol"] = relationship(
        foreign_keys=[target_symbol_id],
        back_populates="incoming_relationships",
    )
