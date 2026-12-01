"""API v1 endpoints for Phase 2 GitHub repository ingestion and file exploration."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.repository import Repository, RepositoryFile
from app.modules.ingestion.exceptions import (
    GitHubAPIError,
    InvalidGitHubUrlError,
    PathTraversalError,
    PrivateRepositoryError,
    RepositoryNotFoundError,
    RepositoryTooLargeError,
)
from app.modules.ingestion.service import (
    RepositoryAlreadyExistsError,
    RepositoryBusyError,
    delete_repository_and_workspace,
    get_language_breakdown,
    safe_read_repository_file,
    schedule_reanalysis,
    submit_repository,
)
from app.schemas.repository import (
    RepositoryDetailResponse,
    RepositoryFileContentResponse,
    RepositoryFileListResponse,
    RepositoryFileResponse,
    RepositoryListResponse,
    RepositorySubmitRequest,
    RepositorySummaryResponse,
)

router = APIRouter(prefix="/repositories", tags=["Repositories"])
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
    "",
    response_model=RepositorySummaryResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Submit a public GitHub repository for ingestion",
)
def create_repository(
    payload: RepositorySubmitRequest,
    background_tasks: BackgroundTasks,
    db: DbSession,
) -> RepositorySummaryResponse:
    """Validate URL, fetch GitHub metadata, and enqueue background cloning & file scanning."""
    try:
        repo = submit_repository(db, payload.url, background_tasks)
    except InvalidGitHubUrlError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
    except PrivateRepositoryError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except RepositoryNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except RepositoryTooLargeError as exc:
        raise HTTPException(status_code=status.HTTP_413_CONTENT_TOO_LARGE, detail=str(exc)) from exc
    except RepositoryAlreadyExistsError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Repository '{exc.existing_repo.full_name}' is already registered.",
        ) from exc
    except GitHubAPIError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc

    return RepositorySummaryResponse.model_validate(repo)


@router.get(
    "",
    response_model=RepositoryListResponse,
    summary="List registered repositories",
)
def list_repositories(db: DbSession) -> RepositoryListResponse:
    """Return all submitted repositories ordered by most recently updated."""
    repos = db.scalars(select(Repository).order_by(Repository.updated_at.desc())).all()
    items = [RepositorySummaryResponse.model_validate(repo) for repo in repos]
    return RepositoryListResponse(items=items, total=len(items))


@router.get(
    "/{repo_id}",
    response_model=RepositoryDetailResponse,
    summary="Get repository details and language breakdown",
)
def get_repository(repo_id: UUID, db: DbSession) -> RepositoryDetailResponse:
    """Return repository metadata, analysis status, and tracked language counts."""
    repo = _get_repo_or_404(db, repo_id)
    breakdown = get_language_breakdown(db, repo.id)
    ignored_count = db.scalar(
        select(func.count(RepositoryFile.id)).where(
            RepositoryFile.repository_id == repo.id,
            RepositoryFile.is_ignored.is_(True),
        )
    ) or 0

    summary = RepositorySummaryResponse.model_validate(repo)
    return RepositoryDetailResponse(
        **summary.model_dump(),
        language_breakdown=breakdown,
        ignored_files_count=int(ignored_count),
    )


@router.post(
    "/{repo_id}/reanalyze",
    response_model=RepositorySummaryResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Re-run ingestion for an existing repository",
)
def reanalyze_repository(
    repo_id: UUID,
    background_tasks: BackgroundTasks,
    db: DbSession,
) -> RepositorySummaryResponse:
    """Refresh GitHub metadata and enqueue a fresh clone & file scan."""
    repo = _get_repo_or_404(db, repo_id)
    try:
        updated = schedule_reanalysis(db, repo, background_tasks)
    except RepositoryBusyError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except PrivateRepositoryError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except RepositoryNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except RepositoryTooLargeError as exc:
        raise HTTPException(status_code=status.HTTP_413_CONTENT_TOO_LARGE, detail=str(exc)) from exc
    except GitHubAPIError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc

    return RepositorySummaryResponse.model_validate(updated)


@router.get(
    "/{repo_id}/files",
    response_model=RepositoryFileListResponse,
    summary="List scanned repository files",
)
def list_repository_files(
    repo_id: UUID,
    db: DbSession,
    include_ignored: bool = Query(default=False),
    language: str | None = Query(default=None),
    search: str | None = Query(default=None),
) -> RepositoryFileListResponse:
    """Return discovered files for a repository with optional filters."""
    _get_repo_or_404(db, repo_id)

    stmt = select(RepositoryFile).where(RepositoryFile.repository_id == repo_id)
    if not include_ignored:
        stmt = stmt.where(RepositoryFile.is_ignored.is_(False))
    if language:
        stmt = stmt.where(RepositoryFile.language == language)
    if search:
        stmt = stmt.where(RepositoryFile.file_path.ilike(f"%{search.strip()}%"))

    stmt = stmt.order_by(RepositoryFile.file_path.asc())
    files = db.scalars(stmt).all()
    items = [RepositoryFileResponse.model_validate(item) for item in files]
    return RepositoryFileListResponse(items=items, total=len(items))


@router.get(
    "/{repo_id}/files/content",
    response_model=RepositoryFileContentResponse,
    summary="Read a non-ignored source file safely",
)
def get_repository_file_content(
    repo_id: UUID,
    db: DbSession,
    path: str = Query(..., min_length=1),
) -> RepositoryFileContentResponse:
    """Read UTF-8 content of a tracked repository file with path-traversal protection."""
    _get_repo_or_404(db, repo_id)
    try:
        file_row, content = safe_read_repository_file(db, repo_id, path)
    except PathTraversalError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc

    return RepositoryFileContentResponse(
        file_path=file_row.file_path,
        language=file_row.language,
        line_count=file_row.line_count,
        size_bytes=file_row.size_bytes,
        content=content,
    )


@router.delete(
    "/{repo_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a repository and its workspace",
)
def remove_repository(repo_id: UUID, db: DbSession) -> Response:
    """Remove repository metadata and clean up its cloned directory."""
    repo = _get_repo_or_404(db, repo_id)
    delete_repository_and_workspace(db, repo)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
