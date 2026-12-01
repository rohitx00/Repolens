"""Chat session management and RAG question-answering orchestration."""

from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models.chat import ChatMessage, ChatSession
from app.models.code_chunk import CodeChunk
from app.models.repository import Repository
from app.modules.ingestion.exceptions import IngestionError
from app.modules.rag.embedder import EmbedderProtocol
from app.modules.rag.generator import GroundedAnswer, generate_grounded_answer
from app.modules.rag.retriever import HybridRetrievalResult, retrieve_hybrid_context


class RagIndexEmptyError(IngestionError):
    """Raised when chat is invoked before any chunks are indexed for the repository."""


def get_indexed_chunk_count(db: Session, repo_id: UUID) -> int:
    """Return total indexed CodeChunk rows for a repository."""
    count = db.scalar(
        select(func.count(CodeChunk.id)).where(CodeChunk.repository_id == repo_id)
    )
    return int(count or 0)


def list_chat_sessions(db: Session, repo_id: UUID) -> list[ChatSession]:
    """List chat sessions for a repository ordered newest first."""
    return list(
        db.scalars(
            select(ChatSession)
            .where(ChatSession.repository_id == repo_id)
            .order_by(ChatSession.updated_at.desc())
        ).all()
    )


def create_chat_session(
    db: Session,
    repo_id: UUID,
    title: str | None = None,
) -> ChatSession:
    """Create a new repository-scoped chat session."""
    clean_title = (title or "").strip()[:255] or "New conversation"
    session = ChatSession(repository_id=repo_id, title=clean_title)
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


def get_chat_session(db: Session, repo_id: UUID, session_id: UUID) -> ChatSession | None:
    """Fetch a chat session belonging to `repo_id`."""
    return db.scalar(
        select(ChatSession).where(
            ChatSession.id == session_id,
            ChatSession.repository_id == repo_id,
        )
    )


def list_session_messages(db: Session, session_id: UUID) -> list[ChatMessage]:
    """Return all messages in chronological order for a chat session."""
    return list(
        db.scalars(
            select(ChatMessage)
            .where(ChatMessage.session_id == session_id)
            .order_by(ChatMessage.created_at.asc())
        ).all()
    )


def delete_chat_session(db: Session, session: ChatSession) -> None:
    """Delete a chat session and all its messages."""
    db.delete(session)
    db.commit()


def ask_repository_question(
    db: Session,
    repo: Repository,
    session: ChatSession,
    question: str,
    *,
    settings: Settings | None = None,
    embedder: EmbedderProtocol | None = None,
    groq_client: Any = None,
) -> tuple[ChatMessage, ChatMessage, HybridRetrievalResult, GroundedAnswer]:
    """Run hybrid retrieval + Groq grounded generation and persist user/assistant messages."""
    active_settings = settings or get_settings()
    if get_indexed_chunk_count(db, repo.id) == 0:
        raise RagIndexEmptyError(
            f"Repository '{repo.full_name}' has no RAG index yet. Click 'Index for RAG' first."
        )

    prior_messages = list_session_messages(db, session.id)
    history = [(msg.role, msg.content) for msg in prior_messages]

    retrieval = retrieve_hybrid_context(
        db,
        repo.id,
        question,
        settings=active_settings,
        embedder=embedder,
    )

    grounded = generate_grounded_answer(
        repo_full_name=repo.full_name,
        question=question,
        retrieval=retrieval,
        history=history,
        settings=active_settings,
        groq_client=groq_client,
    )

    user_msg = ChatMessage(
        session_id=session.id,
        role="user",
        content=question.strip(),
        citations=None,
    )
    citations_payload = [
        {
            "file_path": c.file_path,
            "start_line": c.start_line,
            "end_line": c.end_line,
            "symbol_name": c.symbol_name,
            "reason": c.reason,
        }
        for c in grounded.citations
    ]
    assistant_msg = ChatMessage(
        session_id=session.id,
        role="assistant",
        content=grounded.answer,
        citations=citations_payload,
    )

    if session.title == "New conversation":
        session.title = question.strip()[:72]

    db.add_all([user_msg, assistant_msg])
    db.commit()
    db.refresh(user_msg)
    db.refresh(assistant_msg)
    return user_msg, assistant_msg, retrieval, grounded
