"""Repository ingestion orchestration and safe file retrieval service."""

import logging
import re
import time
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from uuid import UUID

from fastapi import BackgroundTasks
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.database import SessionLocal
from app.models.repository import Repository, RepositoryFile
from app.modules.analysis.service import run_static_analysis_for_repo
from app.modules.ingestion.exceptions import (
    AnalysisTimeoutError,
    IngestionError,
    PathTraversalError,
)
from app.modules.ingestion.file_scanner import scan_repository_directory
from app.modules.ingestion.github_client import fetch_github_repo_metadata
from app.modules.ingestion.repo_fetcher import clone_public_repository, safe_remove_directory
from app.modules.ingestion.url_validator import validate_github_repo_url

logger = logging.getLogger(__name__)

IN_PROGRESS_STATUSES: frozenset[str] = frozenset({"pending", "cloning", "parsing", "indexing"})


class RepositoryAlreadyExistsError(IngestionError):
    """Raised when attempting to submit a repository that already exists."""

    def __init__(self, existing_repo: Repository) -> None:
        self.existing_repo = existing_repo
        super().__init__(f"Repository '{existing_repo.full_name}' is already registered.")


class RepositoryBusyError(IngestionError):
    """Raised when an ingestion job is already active for a repository."""


def get_repo_workspace_dir(repo_id: UUID, settings: Settings | None = None) -> Path:
    """Return the isolated workspace directory path for a repository."""
    active_settings = settings or get_settings()
    return active_settings.repos_work_path / str(repo_id)


def submit_repository(
    db: Session,
    raw_url: str,
    background_tasks: BackgroundTasks,
    *,
    settings: Settings | None = None,
) -> Repository:
    """Validate URL, fetch pre-flight GitHub metadata, persist record, and schedule ingestion."""
    active_settings = settings or get_settings()
    parsed = validate_github_repo_url(raw_url)

    existing = db.scalar(
        select(Repository).where(Repository.full_name == parsed.full_name)
    )
    if existing is not None:
        raise RepositoryAlreadyExistsError(existing)

    metadata = fetch_github_repo_metadata(
        parsed,
        max_repo_size_mb=active_settings.max_repo_size_mb,
        github_token=active_settings.github_token,
    )

    repo = Repository(
        owner=metadata.owner,
        name=metadata.name,
        full_name=metadata.full_name,
        url=metadata.html_url,
        description=metadata.description,
        default_branch=metadata.default_branch,
        primary_language=metadata.primary_language,
        analysis_status="pending",
    )
    db.add(repo)
    db.commit()
    db.refresh(repo)

    background_tasks.add_task(run_ingestion_pipeline, repo.id)
    return repo


def schedule_reanalysis(
    db: Session,
    repo: Repository,
    background_tasks: BackgroundTasks,
    *,
    settings: Settings | None = None,
) -> Repository:
    """Reset status and enqueue a fresh ingestion run for an existing repository."""
    active_settings = settings or get_settings()
    if repo.analysis_status in IN_PROGRESS_STATUSES:
        raise RepositoryBusyError(
            f"Repository '{repo.full_name}' is currently '{repo.analysis_status}'."
        )

    parsed = validate_github_repo_url(repo.url)
    metadata = fetch_github_repo_metadata(
        parsed,
        max_repo_size_mb=active_settings.max_repo_size_mb,
        github_token=active_settings.github_token,
    )

    repo.description = metadata.description
    repo.default_branch = metadata.default_branch
    repo.primary_language = metadata.primary_language
    repo.analysis_status = "pending"
    repo.error_message = None
    db.commit()
    db.refresh(repo)

    background_tasks.add_task(run_ingestion_pipeline, repo.id)
    return repo


def _sanitize_error_message(
    raw_message: str,
    *,
    workspace_dir: Path,
    settings: Settings,
) -> str:
    """Strip configured secrets and host filesystem paths before persisting/returning errors."""
    sanitized = raw_message
    for secret in (
        settings.github_token,
        settings.groq_api_key,
        settings.gemini_api_key,
        settings.database_url,
    ):
        clean_secret = secret.strip()
        if clean_secret:
            sanitized = sanitized.replace(clean_secret, "[REDACTED]")

    for path_obj in (workspace_dir, workspace_dir.resolve(), settings.repos_work_path):
        path_str = str(path_obj)
        if path_str:
            sanitized = sanitized.replace(path_str, "<workspace>")

    sanitized = re.sub(r"https://[^/@\s]+:[^/@\s]+@", "https://[REDACTED]@", sanitized)
    return sanitized[:1000]


def run_ingestion_pipeline(
    repo_id: UUID,
    *,
    session_factory: sessionmaker[Session] = SessionLocal,
    settings: Settings | None = None,
) -> None:
    """Execute Phase 2 cloning, file scanning, and status persistence for a repository."""
    active_settings = settings or get_settings()
    workspace_dir = get_repo_workspace_dir(repo_id, active_settings)
    deadline = time.monotonic() + active_settings.analysis_timeout_seconds

    with session_factory() as db:
        repo = db.get(Repository, repo_id)
        if repo is None:
            logger.warning("Skipping ingestion for missing repository %s", repo_id)
            return

        try:
            repo.analysis_status = "cloning"
            repo.error_message = None
            db.commit()

            remaining_clone = max(1, int(deadline - time.monotonic()))
            cloned = clone_public_repository(
                repo.url,
                repo.default_branch,
                workspace_dir,
                timeout_seconds=remaining_clone,
            )

            if time.monotonic() > deadline:
                raise AnalysisTimeoutError(
                    f"Ingestion exceeded {active_settings.analysis_timeout_seconds}s time limit."
                )

            repo.analyzed_commit_sha = cloned.commit_sha
            repo.analysis_status = "indexing"
            db.commit()

            scan_summary = scan_repository_directory(
                cloned.work_dir,
                max_file_size_kb=active_settings.max_file_size_kb,
                max_repo_size_mb=active_settings.max_repo_size_mb,
                max_files_per_repo=active_settings.max_files_per_repo,
            )

            db.execute(delete(RepositoryFile).where(RepositoryFile.repository_id == repo.id))

            file_rows = [
                RepositoryFile(
                    repository_id=repo.id,
                    file_path=item.file_path,
                    file_name=item.file_name,
                    extension=item.extension,
                    language=item.language,
                    size_bytes=item.size_bytes,
                    line_count=item.line_count,
                    content_hash=item.content_hash,
                    is_ignored=item.is_ignored,
                    ignore_reason=item.ignore_reason,
                )
                for item in scan_summary.files
            ]
            if file_rows:
                db.add_all(file_rows)

            repo.total_files = scan_summary.tracked_file_count
            repo.total_size_bytes = scan_summary.total_tracked_size_bytes
            if scan_summary.primary_language:
                repo.primary_language = scan_summary.primary_language
            repo.analysis_status = "parsing"
            db.commit()

            symbol_count, rel_count = run_static_analysis_for_repo(
                db,
                repo,
                workspace_dir=cloned.work_dir,
                settings=active_settings,
                deadline=deadline,
            )

            repo.last_analyzed_at = datetime.now(UTC)
            repo.analysis_status = "ready"
            repo.error_message = None
            db.commit()
            logger.info(
                "Ingested repository %s (%s): %d tracked files, %d symbols, %d edges",
                repo.full_name,
                cloned.commit_sha[:8],
                scan_summary.tracked_file_count,
                symbol_count,
                rel_count,
            )
        except Exception as exc:
            db.rollback()
            safe_remove_directory(workspace_dir)
            failed_repo = db.get(Repository, repo_id)
            if failed_repo is not None:
                failed_repo.analysis_status = "failed"
                failed_repo.error_message = _sanitize_error_message(
                    str(exc),
                    workspace_dir=workspace_dir,
                    settings=active_settings,
                )
                db.commit()
            logger.exception("Ingestion failed for repository %s: %s", repo_id, exc)


def get_language_breakdown(db: Session, repo_id: UUID) -> dict[str, int]:
    """Return tracked file counts grouped by detected language."""
    rows = db.execute(
        select(RepositoryFile.language, func.count(RepositoryFile.id))
        .where(
            RepositoryFile.repository_id == repo_id,
            RepositoryFile.is_ignored.is_(False),
            RepositoryFile.language.is_not(None),
        )
        .group_by(RepositoryFile.language)
        .order_by(func.count(RepositoryFile.id).desc())
    ).all()
    return {str(lang): int(count) for lang, count in rows}


def delete_repository_and_workspace(
    db: Session,
    repo: Repository,
    *,
    settings: Settings | None = None,
) -> None:
    """Delete repository row (cascading children) and remove cloned workspace directory."""
    workspace_dir = get_repo_workspace_dir(repo.id, settings)
    db.delete(repo)
    db.commit()
    safe_remove_directory(workspace_dir)


def safe_read_repository_file(
    db: Session,
    repo_id: UUID,
    relative_path: str,
    *,
    settings: Settings | None = None,
) -> tuple[RepositoryFile, str]:
    """Safely read a non-ignored repository file's UTF-8 text content."""
    normalized_input = relative_path.replace("\\", "/").strip("/")
    posix_path = PurePosixPath(normalized_input)
    if (
        not normalized_input
        or posix_path.is_absolute()
        or ".." in posix_path.parts
    ):
        raise PathTraversalError("Invalid file path.")

    normalized_str = posix_path.as_posix()
    file_row = db.scalar(
        select(RepositoryFile).where(
            RepositoryFile.repository_id == repo_id,
            RepositoryFile.file_path == normalized_str,
        )
    )
    if file_row is None:
        raise FileNotFoundError(f"File '{normalized_str}' not found in repository.")
    if file_row.is_ignored:
        raise ValueError(
            f"File '{normalized_str}' is ignored ({file_row.ignore_reason or 'filtered'})."
        )

    workspace_dir = get_repo_workspace_dir(repo_id, settings).resolve()
    candidate_file = workspace_dir / normalized_str
    if candidate_file.is_symlink():
        raise PathTraversalError("Symlink files are not permitted.")
    target_file = candidate_file.resolve()
    if not target_file.is_relative_to(workspace_dir) or not target_file.is_file():
        raise PathTraversalError("Resolved file path is outside repository workspace.")

    content = target_file.read_text(encoding="utf-8", errors="replace")
    return file_row, content
