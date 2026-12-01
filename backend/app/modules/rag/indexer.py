"""Vector (pgvector) and Full-Text Search (TSVECTOR) repository indexing service."""

import logging
from collections import defaultdict
from pathlib import Path
from uuid import UUID

from fastapi import BackgroundTasks
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.database import SessionLocal
from app.models.code_chunk import CodeChunk
from app.models.code_graph import CodeSymbol
from app.models.repository import Repository, RepositoryFile
from app.modules.ingestion.exceptions import IngestionError, PathTraversalError
from app.modules.rag.chunker import PreparedChunk, chunk_repository_file
from app.modules.rag.embedder import EmbedderProtocol, get_embedder

logger = logging.getLogger(__name__)

_BUSY_STATUSES: frozenset[str] = frozenset({"pending", "cloning", "parsing", "indexing"})


class RagIndexingBusyError(IngestionError):
    """Raised when attempting to index a repository that is already busy."""


class RagWorkspaceMissingError(IngestionError):
    """Raised when a repository workspace snapshot is missing on disk."""


def index_repository_for_rag(
    db: Session,
    repo: Repository,
    *,
    workspace_dir: Path | None = None,
    settings: Settings | None = None,
    embedder: EmbedderProtocol | None = None,
) -> int:
    """Chunk tracked files, embed with Jina locally, and store vectors + FTS in PostgreSQL."""
    active_settings = settings or get_settings()
    root_dir = (workspace_dir or (active_settings.repos_work_path / str(repo.id))).resolve()
    if not root_dir.is_dir():
        raise RagWorkspaceMissingError(
            f"Cloned workspace for '{repo.full_name}' is unavailable. Re-analyze first."
        )

    files = db.scalars(
        select(RepositoryFile)
        .where(RepositoryFile.repository_id == repo.id, RepositoryFile.is_ignored.is_(False))
        .order_by(RepositoryFile.file_path.asc())
    ).all()

    symbols = db.scalars(
        select(CodeSymbol).where(CodeSymbol.repository_id == repo.id)
    ).all()
    symbols_by_file: dict[UUID, list[CodeSymbol]] = defaultdict(list)
    for sym in symbols:
        symbols_by_file[sym.file_id].append(sym)

    prepared: list[PreparedChunk] = []
    for repo_file in files:
        candidate = root_dir / repo_file.file_path
        if candidate.is_symlink():
            raise PathTraversalError(f"Symlink file rejected: {repo_file.file_path}")
        resolved = candidate.resolve()
        if not resolved.is_relative_to(root_dir):
            raise PathTraversalError(f"Unsafe file path detected: {repo_file.file_path}")
        if not resolved.is_file():
            continue

        source_text = resolved.read_text(encoding="utf-8", errors="replace")
        file_chunks = chunk_repository_file(
            file_id=repo_file.id,
            file_path=repo_file.file_path,
            language=repo_file.language,
            source_text=source_text,
            symbols=symbols_by_file.get(repo_file.id, []),
            starting_index=len(prepared),
        )
        prepared.extend(file_chunks)

    active_embedder = embedder or get_embedder(active_settings.jina_embedding_model)
    vectors = (
        active_embedder.embed_texts(
            [item.embedding_text for item in prepared],
            batch_size=active_settings.embedding_batch_size,
        )
        if prepared
        else []
    )

    db.execute(delete(CodeChunk).where(CodeChunk.repository_id == repo.id))
    db.flush()

    dialect_name = db.bind.dialect.name if db.bind is not None else "postgresql"
    chunk_rows: list[CodeChunk] = []
    search_texts: dict[UUID, str] = {}

    for item, vec in zip(prepared, vectors, strict=True):
        row = CodeChunk(
            repository_id=repo.id,
            file_id=item.file_id,
            symbol_id=item.symbol_id,
            chunk_index=item.chunk_index,
            chunk_type=item.chunk_type,
            start_line=item.start_line,
            end_line=item.end_line,
            content=item.content,
            token_count=item.token_count,
            embedding=vec,
            search_vector=item.search_text if dialect_name != "postgresql" else None,
        )
        chunk_rows.append(row)

    if chunk_rows:
        db.add_all(chunk_rows)
        db.flush()

        if dialect_name == "postgresql":
            for row, item in zip(chunk_rows, prepared, strict=True):
                search_texts[row.id] = item.search_text
            for chunk_id, s_text in search_texts.items():
                db.execute(
                    update(CodeChunk)
                    .where(CodeChunk.id == chunk_id)
                    .values(search_vector=func.to_tsvector("simple", s_text))
                )

    db.commit()
    return len(chunk_rows)


def schedule_rag_indexing(
    db: Session,
    repo: Repository,
    background_tasks: BackgroundTasks,
    *,
    settings: Settings | None = None,
) -> Repository:
    """Mark repository as indexing and schedule background chunking + Jina embedding."""
    active_settings = settings or get_settings()
    if repo.analysis_status in _BUSY_STATUSES:
        raise RagIndexingBusyError(
            f"Repository '{repo.full_name}' is currently '{repo.analysis_status}'."
        )

    workspace_dir = (active_settings.repos_work_path / str(repo.id)).resolve()
    if not workspace_dir.is_dir():
        raise RagWorkspaceMissingError(
            f"Workspace missing for '{repo.full_name}'. Trigger re-analyze to re-clone first."
        )

    repo.analysis_status = "indexing"
    repo.error_message = None
    db.commit()
    db.refresh(repo)

    background_tasks.add_task(run_rag_indexing_job, repo.id)
    return repo


def run_rag_indexing_job(
    repo_id: UUID,
    *,
    session_factory: sessionmaker[Session] = SessionLocal,
    settings: Settings | None = None,
    embedder: EmbedderProtocol | None = None,
) -> None:
    """Background worker that chunks, embeds, and indexes a repository for RAG chat."""
    active_settings = settings or get_settings()
    with session_factory() as db:
        repo = db.get(Repository, repo_id)
        if repo is None:
            return
        try:
            count = index_repository_for_rag(
                db,
                repo,
                settings=active_settings,
                embedder=embedder,
            )
            repo.analysis_status = "ready"
            repo.error_message = None
            db.commit()
            logger.info("RAG indexing complete for %s: %d chunks", repo.full_name, count)
        except Exception as exc:
            db.rollback()
            failed = db.get(Repository, repo_id)
            if failed is not None:
                failed.analysis_status = "failed"
                failed.error_message = str(exc)[:1000]
                db.commit()
            logger.exception("RAG indexing failed for %s: %s", repo_id, exc)
