"""Pydantic schemas for Phase 5 RAG indexing and codebase chat endpoints."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class RagStatusResponse(BaseModel):
    """RAG indexing readiness and LLM provider availability for a repository."""

    repository_id: UUID
    indexed_chunks: int
    embedding_model: str
    groq_configured: bool
    gemini_fallback_configured: bool = False
    ready: bool


class CitationResponse(BaseModel):
    """Verified source citation attached to an assistant message."""

    file_path: str
    start_line: int
    end_line: int
    symbol_name: str | None = None
    reason: str | None = None


class RetrievedSnippetResponse(BaseModel):
    """Evidence snippet retrieved by hybrid semantic + keyword + graph search."""

    file_path: str
    symbol_qualified_name: str | None = None
    chunk_type: str
    start_line: int
    end_line: int
    content: str
    score: float
    retrieval_sources: list[str]


class ChatSessionCreateRequest(BaseModel):
    """Request payload to create a repository chat session."""

    title: str | None = Field(default=None, max_length=255)


class ChatSessionSummaryResponse(BaseModel):
    """Summary metadata for a chat session."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    repository_id: UUID
    title: str
    created_at: datetime
    updated_at: datetime


class ChatSessionListResponse(BaseModel):
    """Collection wrapper for chat sessions."""

    items: list[ChatSessionSummaryResponse]
    total: int


class ChatMessageResponse(BaseModel):
    """Single persisted user or assistant message."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    session_id: UUID
    role: str
    content: str
    citations: list[CitationResponse] | None = None
    created_at: datetime


class ChatSessionDetailResponse(BaseModel):
    """Chat session with full chronological message history."""

    session: ChatSessionSummaryResponse
    messages: list[ChatMessageResponse]


class ChatMessageCreateRequest(BaseModel):
    """User question submitted to the RAG codebase chat."""

    question: str = Field(..., min_length=1, max_length=4000)


class ChatTurnResponse(BaseModel):
    """Complete turn response including persisted messages and retrieved snippets."""

    user_message: ChatMessageResponse
    assistant_message: ChatMessageResponse
    retrieved_snippets: list[RetrievedSnippetResponse]
    model: str
