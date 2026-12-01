"""API v1 endpoints for Phase 5 RAG indexing and AI codebase chat."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.models.repository import Repository
from app.modules.rag.generator import GroqConfigurationError
from app.modules.rag.indexer import (
    RagIndexingBusyError,
    RagWorkspaceMissingError,
    schedule_rag_indexing,
)
from app.modules.rag.service import (
    RagIndexEmptyError,
    ask_repository_question,
    create_chat_session,
    delete_chat_session,
    get_chat_session,
    get_indexed_chunk_count,
    list_chat_sessions,
    list_session_messages,
)
from app.schemas.chat import (
    ChatMessageCreateRequest,
    ChatMessageResponse,
    ChatSessionCreateRequest,
    ChatSessionDetailResponse,
    ChatSessionListResponse,
    ChatSessionSummaryResponse,
    ChatTurnResponse,
    RagStatusResponse,
    RetrievedSnippetResponse,
)
from app.schemas.repository import RepositorySummaryResponse

router = APIRouter(prefix="/repositories", tags=["RAG & Codebase Chat"])
DbSession = Annotated[Session, Depends(get_db)]


def _get_repo_or_404(db: Session, repo_id: UUID) -> Repository:
    repo = db.get(Repository, repo_id)
    if repo is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Repository '{repo_id}' not found.",
        )
    return repo


@router.post(
    "/{repo_id}/index-rag",
    response_model=RepositorySummaryResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Chunk and embed repository files for RAG chat",
)
def trigger_rag_indexing(
    repo_id: UUID,
    background_tasks: BackgroundTasks,
    db: DbSession,
) -> RepositorySummaryResponse:
    """Chunk source/docs and generate local Jina v2 embeddings in PostgreSQL pgvector."""
    repo = _get_repo_or_404(db, repo_id)
    try:
        updated = schedule_rag_indexing(db, repo, background_tasks)
    except (RagIndexingBusyError, RagWorkspaceMissingError) as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    return RepositorySummaryResponse.model_validate(updated)


@router.get(
    "/{repo_id}/rag-status",
    response_model=RagStatusResponse,
    summary="Check RAG index and Groq configuration status",
)
def get_rag_status(repo_id: UUID, db: DbSession) -> RagStatusResponse:
    """Return indexed chunk count, active embedding model, and Groq readiness."""
    _get_repo_or_404(db, repo_id)
    settings = get_settings()
    chunk_count = get_indexed_chunk_count(db, repo_id)
    return RagStatusResponse(
        repository_id=repo_id,
        indexed_chunks=chunk_count,
        embedding_model=settings.jina_embedding_model,
        groq_configured=bool(settings.groq_api_key.strip()),
        gemini_fallback_configured=bool(settings.gemini_api_key.strip()),
        ready=chunk_count > 0,
    )


@router.get(
    "/{repo_id}/chat/sessions",
    response_model=ChatSessionListResponse,
    summary="List chat sessions for a repository",
)
def get_sessions(repo_id: UUID, db: DbSession) -> ChatSessionListResponse:
    """List repository-scoped chat conversations."""
    _get_repo_or_404(db, repo_id)
    sessions = list_chat_sessions(db, repo_id)
    items = [ChatSessionSummaryResponse.model_validate(s) for s in sessions]
    return ChatSessionListResponse(items=items, total=len(items))


@router.post(
    "/{repo_id}/chat/sessions",
    response_model=ChatSessionSummaryResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new chat session",
)
def create_session(
    repo_id: UUID,
    payload: ChatSessionCreateRequest,
    db: DbSession,
) -> ChatSessionSummaryResponse:
    """Create a conversation thread for asking questions about a repository."""
    _get_repo_or_404(db, repo_id)
    session = create_chat_session(db, repo_id, title=payload.title)
    return ChatSessionSummaryResponse.model_validate(session)


@router.get(
    "/{repo_id}/chat/sessions/{session_id}",
    response_model=ChatSessionDetailResponse,
    summary="Get a chat session and its message history",
)
def get_session_detail(
    repo_id: UUID,
    session_id: UUID,
    db: DbSession,
) -> ChatSessionDetailResponse:
    """Return session metadata and chronological message history."""
    _get_repo_or_404(db, repo_id)
    session = get_chat_session(db, repo_id, session_id)
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Chat session '{session_id}' not found.",
        )
    messages = list_session_messages(db, session.id)
    return ChatSessionDetailResponse(
        session=ChatSessionSummaryResponse.model_validate(session),
        messages=[ChatMessageResponse.model_validate(m) for m in messages],
    )


@router.delete(
    "/{repo_id}/chat/sessions/{session_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a chat session",
)
def remove_session(repo_id: UUID, session_id: UUID, db: DbSession) -> Response:
    """Delete a chat conversation and its messages."""
    _get_repo_or_404(db, repo_id)
    session = get_chat_session(db, repo_id, session_id)
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Chat session '{session_id}' not found.",
        )
    delete_chat_session(db, session)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{repo_id}/chat/sessions/{session_id}/messages",
    response_model=ChatTurnResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Ask a natural-language question about the repository",
)
def post_chat_message(
    repo_id: UUID,
    session_id: UUID,
    payload: ChatMessageCreateRequest,
    db: DbSession,
) -> ChatTurnResponse:
    """Run hybrid RAG retrieval + Groq generation and return an evidence-backed response."""
    repo = _get_repo_or_404(db, repo_id)
    session = get_chat_session(db, repo_id, session_id)
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Chat session '{session_id}' not found.",
        )

    try:
        user_msg, assistant_msg, retrieval, grounded = ask_repository_question(
            db,
            repo,
            session,
            payload.question,
        )
    except RagIndexEmptyError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except GroqConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

    return ChatTurnResponse(
        user_message=ChatMessageResponse.model_validate(user_msg),
        assistant_message=ChatMessageResponse.model_validate(assistant_msg),
        retrieved_snippets=[
            RetrievedSnippetResponse(
                file_path=c.file_path,
                symbol_qualified_name=c.symbol_qualified_name,
                chunk_type=c.chunk_type,
                start_line=c.start_line,
                end_line=c.end_line,
                content=c.content,
                score=c.score,
                retrieval_sources=c.retrieval_sources,
            )
            for c in retrieval.chunks
        ],
        model=grounded.model,
    )
