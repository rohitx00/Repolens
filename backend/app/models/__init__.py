"""Expose all ORM models so Alembic autogenerate discovers every table."""

from app.models.base import Base
from app.models.chat import ChatMessage, ChatSession
from app.models.code_chunk import CodeChunk
from app.models.code_graph import CodeRelationship, CodeSymbol
from app.models.repository import Repository, RepositoryFile

__all__ = [
    "Base",
    "Repository",
    "RepositoryFile",
    "CodeSymbol",
    "CodeRelationship",
    "CodeChunk",
    "ChatSession",
    "ChatMessage",
]
