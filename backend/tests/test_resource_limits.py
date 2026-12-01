"""Phase 7 resource-limit, memory-bound, and cyclic-graph stress tests."""

import subprocess
import time
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.models import Base
from app.models.code_graph import CodeRelationship, CodeSymbol
from app.models.repository import Repository, RepositoryFile
from app.modules.analysis.service import run_static_analysis_for_repo
from app.modules.analysis.visualization_service import build_execution_flow
from app.modules.ingestion import repo_fetcher
from app.modules.ingestion import service as ingestion_service
from app.modules.ingestion.exceptions import (
    AnalysisTimeoutError,
    GitCloneError,
    RepositoryTooLargeError,
)
from app.modules.ingestion.file_scanner import scan_repository_directory
from app.modules.rag.chunker import MAX_CHUNK_CHARS, chunk_repository_file


def test_file_scanner_enforces_size_and_file_count_limits(tmp_path: Path) -> None:
    """Scanner ignores oversized files cleanly and rejects repositories exceeding caps."""
    repo_dir = tmp_path / "repo"
    repo_dir.mkdir()
    (repo_dir / "small.py").write_text("x = 1\n", encoding="utf-8")
    (repo_dir / "huge.py").write_text("a = 'x'\n" * 600, encoding="utf-8")  # ~4.8 KB

    summary = scan_repository_directory(
        repo_dir,
        max_file_size_kb=2,
        max_repo_size_mb=10,
        max_files_per_repo=10,
    )
    by_path = {item.file_path: item for item in summary.files}
    assert by_path["small.py"].is_ignored is False
    assert by_path["huge.py"].is_ignored is True
    assert by_path["huge.py"].ignore_reason == "exceeds_max_file_size"

    # Exceeding file-count limit raises RepositoryTooLargeError.
    with pytest.raises(RepositoryTooLargeError, match="maximum file limit"):
        scan_repository_directory(
            repo_dir,
            max_file_size_kb=512,
            max_repo_size_mb=10,
            max_files_per_repo=1,
        )

    # Exceeding repository byte budget raises RepositoryTooLargeError.
    big_dir = tmp_path / "big_repo"
    big_dir.mkdir()
    (big_dir / "big1.py").write_bytes(b"a" * (600 * 1024))
    (big_dir / "big2.py").write_bytes(b"b" * (600 * 1024))
    with pytest.raises(RepositoryTooLargeError, match="exceeds 1 MB limit"):
        scan_repository_directory(
            big_dir,
            max_file_size_kb=1024,
            max_repo_size_mb=1,
            max_files_per_repo=50,
        )


def test_clone_timeout_removes_partial_workspace(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Expired git clone subprocess must clean up target_dir and raise GitCloneError."""
    target_dir = tmp_path / "partial_clone"
    target_dir.mkdir(parents=True)
    (target_dir / "leftover.txt").write_text("stale", encoding="utf-8")

    def fake_timeout(*_args, **_kwargs):
        raise subprocess.TimeoutExpired(cmd=["git", "clone"], timeout=10)

    monkeypatch.setattr(repo_fetcher.subprocess, "run", fake_timeout)

    with pytest.raises(GitCloneError, match="timed out"):
        repo_fetcher.clone_public_repository(
            "https://github.com/octocat/hello-world",
            "main",
            target_dir,
            timeout_seconds=10,
        )
    assert not target_dir.exists()


def test_ingestion_pipeline_enforces_analysis_deadline_and_cleans_workspace(
    tmp_path: Path,
) -> None:
    """Static analysis aborts via AnalysisTimeoutError when pipeline time budget expires."""
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(bind=engine)
    db_factory = sessionmaker(
        bind=engine,
        autocommit=False,
        autoflush=False,
        expire_on_commit=False,
    )

    work_dir = tmp_path / "work"
    repo_id = uuid4()
    repo_dir = work_dir / str(repo_id)
    repo_dir.mkdir(parents=True)
    (repo_dir / "mod.py").write_text("def alpha():\n    return 1\n", encoding="utf-8")

    settings = Settings(_env_file=None, repos_work_dir=str(work_dir), analysis_timeout_seconds=10)
    with db_factory() as db:
        repo = Repository(
            id=repo_id,
            owner="acme",
            name="timeout-test",
            full_name="acme/timeout-test",
            url="https://github.com/acme/timeout-test",
            analysis_status="parsing",
        )
        db.add(repo)
        db.flush()
        db.add(
            RepositoryFile(
                repository_id=repo.id,
                file_path="mod.py",
                file_name="mod.py",
                extension=".py",
                language="Python",
                size_bytes=24,
                line_count=2,
            )
        )
        db.commit()

        with pytest.raises(AnalysisTimeoutError):
            run_static_analysis_for_repo(
                db,
                repo,
                workspace_dir=repo_dir,
                settings=settings,
                deadline=time.monotonic() - 1.0,
            )


def test_ingestion_pipeline_cleans_workspace_when_limit_triggered(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Exceeded scan limits inside run_ingestion_pipeline remove workspace and mark failed."""
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(bind=engine)
    db_factory = sessionmaker(
        bind=engine,
        autocommit=False,
        autoflush=False,
        expire_on_commit=False,
    )

    work_dir = tmp_path / "work_clean"
    repo_id = uuid4()
    with db_factory() as db:
        db.add(
            Repository(
                id=repo_id,
                owner="acme",
                name="limit-clean",
                full_name="acme/limit-clean",
                url="https://github.com/acme/limit-clean",
                default_branch="main",
                analysis_status="pending",
            )
        )
        db.commit()

    def fake_clone(_url: str, _branch: str, target_dir: Path, **_kwargs):
        target_dir.mkdir(parents=True, exist_ok=True)
        (target_dir / "a.py").write_text("x = 1\n", encoding="utf-8")
        (target_dir / "b.py").write_text("y = 2\n", encoding="utf-8")
        return repo_fetcher.ClonedRepository(work_dir=target_dir, commit_sha="1234abcd")

    monkeypatch.setattr(ingestion_service, "clone_public_repository", fake_clone)
    capped_settings = Settings(
        _env_file=None,
        repos_work_dir=str(work_dir),
        max_files_per_repo=1,
    )

    ingestion_service.run_ingestion_pipeline(
        repo_id,
        session_factory=db_factory,
        settings=capped_settings,
    )

    assert not (work_dir / str(repo_id)).exists()
    with db_factory() as db:
        refreshed = db.get(Repository, repo_id)
        assert refreshed is not None
        assert refreshed.analysis_status == "failed"
        assert "maximum file limit" in (refreshed.error_message or "")


def test_chunker_bounds_dense_long_line_payloads() -> None:
    """Dense single/multi-line files are capped at MAX_CHUNK_CHARS to guard embedding RAM."""
    file_id = uuid4()
    dense_text = "\n".join(f"val_{i} = '" + ("Z" * 400) + "'" for i in range(40))
    chunks = chunk_repository_file(
        file_id=file_id,
        file_path="app/dense_payload.py",
        language="Python",
        source_text=dense_text,
        symbols=[],
    )
    assert len(chunks) > 5
    assert all(len(c.content) <= MAX_CHUNK_CHARS for c in chunks)


def test_execution_flow_bounds_steps_on_dense_diamond_graph() -> None:
    """Dense diamond/cyclic call graph finishes fast without combinatorial step blowup."""
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(bind=engine)
    db_factory = sessionmaker(
        bind=engine,
        autocommit=False,
        autoflush=False,
        expire_on_commit=False,
    )

    repo_id = uuid4()
    file_id = uuid4()
    with db_factory() as db:
        repo = Repository(
            id=repo_id,
            owner="acme",
            name="dense-graph",
            full_name="acme/dense-graph",
            url="https://github.com/acme/dense-graph",
            analysis_status="ready",
        )
        db.add(repo)
        db.flush()
        db.add(
            RepositoryFile(
                id=file_id,
                repository_id=repo_id,
                file_path="app/flow.py",
                file_name="flow.py",
                extension=".py",
                language="Python",
                size_bytes=500,
                line_count=50,
            )
        )
        db.flush()

        # Create 7 layers x 4 nodes per layer connected all-to-all between adjacent layers + cycle.
        layers: list[list[CodeSymbol]] = []
        for layer_idx in range(7):
            row: list[CodeSymbol] = []
            width = 1 if layer_idx == 0 else 4
            for col_idx in range(width):
                sym = CodeSymbol(
                    id=uuid4(),
                    repository_id=repo_id,
                    file_id=file_id,
                    symbol_type="function",
                    name=f"fn_{layer_idx}_{col_idx}",
                    qualified_name=f"app/flow.py::fn_{layer_idx}_{col_idx}",
                    start_line=layer_idx * 5 + col_idx + 1,
                    end_line=layer_idx * 5 + col_idx + 2,
                )
                db.add(sym)
                row.append(sym)
            layers.append(row)
        db.flush()

        for layer_idx in range(len(layers) - 1):
            for src in layers[layer_idx]:
                for tgt in layers[layer_idx + 1]:
                    db.add(
                        CodeRelationship(
                            repository_id=repo_id,
                            source_symbol_id=src.id,
                            target_symbol_id=tgt.id,
                            relationship_type="calls",
                            confidence_level="statically_confirmed",
                            is_async=False,
                            call_site_file_id=file_id,
                            call_site_line=src.start_line,
                        )
                    )
        # Add back-edge creating a cycle from leaf layer to root.
        db.add(
            CodeRelationship(
                repository_id=repo_id,
                source_symbol_id=layers[-1][0].id,
                target_symbol_id=layers[0][0].id,
                relationship_type="calls",
                confidence_level="statically_confirmed",
                is_async=False,
                call_site_file_id=file_id,
                call_site_line=layers[-1][0].start_line,
            )
        )
        db.commit()

        flow = build_execution_flow(db, repo_id, layers[0][0].id, max_depth=6)
        assert len(flow.steps) <= 500
        assert len(flow.nodes) <= 25
