"""Static code analysis orchestration service (Phase 3)."""

import logging
import time
from pathlib import Path
from uuid import UUID

from fastapi import BackgroundTasks
from sqlalchemy import delete, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.database import SessionLocal
from app.models.code_graph import CodeRelationship, CodeSymbol
from app.models.repository import Repository, RepositoryFile
from app.modules.analysis.extractor_base import FileParseResult
from app.modules.analysis.graph_builder import build_code_knowledge_graph
from app.modules.analysis.js_ts_extractor import parse_js_ts_file
from app.modules.analysis.parser_registry import SUPPORTED_LANGUAGES
from app.modules.analysis.python_extractor import parse_python_file
from app.modules.ingestion.exceptions import (
    AnalysisTimeoutError,
    IngestionError,
    PathTraversalError,
)

logger = logging.getLogger(__name__)

_BUSY_STATUSES: frozenset[str] = frozenset({"pending", "cloning", "parsing", "indexing"})


class AnalysisBusyError(IngestionError):
    """Raised when static analysis cannot run because repository is currently busy."""


class AnalysisWorkspaceMissingError(IngestionError):
    """Raised when a repository has no local workspace snapshot to parse."""


def parse_repository_file(file_path: str, language: str, source_code: str) -> FileParseResult:
    """Dispatch a source file to its Tree-sitter AST extractor."""
    if language == "Python":
        return parse_python_file(file_path, source_code)
    if language in {"JavaScript", "JSX", "TypeScript", "TSX"}:
        return parse_js_ts_file(file_path, language, source_code)
    raise ValueError(f"Language '{language}' is not supported by Tree-sitter analysis.")


def run_static_analysis_for_repo(
    db: Session,
    repo: Repository,
    *,
    workspace_dir: Path | None = None,
    settings: Settings | None = None,
    deadline: float | None = None,
) -> tuple[int, int]:
    """Parse all supported tracked files in a repository and store its knowledge graph."""
    active_settings = settings or get_settings()
    active_deadline = (
        deadline
        if deadline is not None
        else time.monotonic() + active_settings.analysis_timeout_seconds
    )
    root_dir = (workspace_dir or (active_settings.repos_work_path / str(repo.id))).resolve()
    if not root_dir.is_dir():
        raise AnalysisWorkspaceMissingError(
            f"Cloned workspace for '{repo.full_name}' is unavailable. Re-analyze the repository."
        )

    tracked_files = db.scalars(
        select(RepositoryFile)
        .where(
            RepositoryFile.repository_id == repo.id,
            RepositoryFile.is_ignored.is_(False),
            RepositoryFile.language.in_(SUPPORTED_LANGUAGES),
        )
        .order_by(RepositoryFile.file_path.asc())
    ).all()

    file_id_by_path: dict[str, UUID] = {}
    parse_results: list[FileParseResult] = []

    for repo_file in tracked_files:
        if time.monotonic() > active_deadline:
            raise AnalysisTimeoutError(
                f"Static analysis exceeded {active_settings.analysis_timeout_seconds}s time limit."
            )
        if not repo_file.language:
            continue
        candidate = root_dir / repo_file.file_path
        if candidate.is_symlink():
            raise PathTraversalError(f"Symlink file rejected: {repo_file.file_path}")
        resolved = candidate.resolve()
        if not resolved.is_relative_to(root_dir):
            raise PathTraversalError(f"Unsafe file path detected: {repo_file.file_path}")
        if not resolved.is_file():
            continue

        source_code = resolved.read_text(encoding="utf-8", errors="replace")
        try:
            parsed = parse_repository_file(repo_file.file_path, repo_file.language, source_code)
        except Exception as exc:
            logger.warning("Tree-sitter parse skipped for %s: %s", repo_file.file_path, exc)
            continue

        file_id_by_path[repo_file.file_path] = repo_file.id
        parse_results.append(parsed)

    graph = build_code_knowledge_graph(repo.id, parse_results, file_id_by_path)

    db.execute(delete(CodeRelationship).where(CodeRelationship.repository_id == repo.id))
    db.execute(delete(CodeSymbol).where(CodeSymbol.repository_id == repo.id))
    db.flush()

    if graph.symbols:
        db.add_all(graph.symbols)
        db.flush()
    if graph.relationships:
        db.add_all(graph.relationships)

    db.commit()
    return len(graph.symbols), len(graph.relationships)


def schedule_static_analysis(
    db: Session,
    repo: Repository,
    background_tasks: BackgroundTasks,
    *,
    settings: Settings | None = None,
) -> Repository:
    """Mark a repository as parsing and enqueue background Tree-sitter static analysis."""
    active_settings = settings or get_settings()
    if repo.analysis_status in _BUSY_STATUSES:
        raise AnalysisBusyError(
            f"Repository '{repo.full_name}' is currently '{repo.analysis_status}'."
        )

    workspace_dir = (active_settings.repos_work_path / str(repo.id)).resolve()
    if not workspace_dir.is_dir():
        raise AnalysisWorkspaceMissingError(
            f"Workspace missing for '{repo.full_name}'. Trigger re-analyze to re-clone first."
        )

    repo.analysis_status = "parsing"
    repo.error_message = None
    db.commit()
    db.refresh(repo)

    background_tasks.add_task(run_static_analysis_job, repo.id)
    return repo


def run_static_analysis_job(
    repo_id: UUID,
    *,
    session_factory: sessionmaker[Session] = SessionLocal,
    settings: Settings | None = None,
) -> None:
    """Background worker executing Phase 3 static analysis for an existing repository."""
    active_settings = settings or get_settings()
    with session_factory() as db:
        repo = db.get(Repository, repo_id)
        if repo is None:
            return
        try:
            symbol_count, edge_count = run_static_analysis_for_repo(
                db,
                repo,
                settings=active_settings,
            )
            repo.analysis_status = "ready"
            repo.error_message = None
            db.commit()
            logger.info(
                "Static analysis complete for %s: %d symbols, %d relationships",
                repo.full_name,
                symbol_count,
                edge_count,
            )
        except Exception as exc:
            db.rollback()
            failed_repo = db.get(Repository, repo_id)
            if failed_repo is not None:
                failed_repo.analysis_status = "failed"
                failed_repo.error_message = str(exc)[:1000]
                db.commit()
            logger.exception("Static analysis failed for %s: %s", repo_id, exc)
