"""Integration tests for Phase 2 /api/v1/repositories ingestion endpoints."""

from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.core.database import get_db
from app.main import app
from app.models import Base
from app.modules.ingestion import service as ingestion_service
from app.modules.ingestion.github_client import GitHubRepoMetadata
from app.modules.ingestion.repo_fetcher import ClonedRepository


@pytest.fixture
def repo_test_client(tmp_path: Path, monkeypatch) -> Generator[TestClient, None, None]:
    """Provide a TestClient backed by an isolated in-memory SQLite DB and temp workspace."""
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(bind=engine)

    test_session_local = sessionmaker(
        bind=engine,
        autocommit=False,
        autoflush=False,
        expire_on_commit=False,
    )

    test_settings = Settings(
        _env_file=None,
        repos_work_dir=str(tmp_path / "workspaces"),
    )

    def override_get_db() -> Generator[Session, None, None]:
        db = test_session_local()
        try:
            yield db
        finally:
            db.close()

    def fake_fetch_metadata(parsed_repo, **_kwargs) -> GitHubRepoMetadata:
        return GitHubRepoMetadata(
            owner=parsed_repo.owner,
            name=parsed_repo.name,
            full_name=parsed_repo.full_name,
            html_url=parsed_repo.canonical_url,
            description="Mocked test repository",
            default_branch="main",
            primary_language="Python",
            size_kb=20,
            is_private=False,
        )

    def fake_clone(_url: str, _branch: str, target_dir: Path, **_kwargs) -> ClonedRepository:
        target_dir.mkdir(parents=True, exist_ok=True)
        (target_dir / "app.py").write_text("def greet():\n    return 'hi'\n", encoding="utf-8")
        (target_dir / "README.md").write_text("# Test Repo\n", encoding="utf-8")
        (target_dir / "package-lock.json").write_text("{}", encoding="utf-8")
        return ClonedRepository(work_dir=target_dir, commit_sha="deadbeef1234567890")

    monkeypatch.setattr(ingestion_service, "fetch_github_repo_metadata", fake_fetch_metadata)
    monkeypatch.setattr(ingestion_service, "clone_public_repository", fake_clone)
    monkeypatch.setattr(ingestion_service, "get_settings", lambda: test_settings)

    original_run_pipeline = ingestion_service.run_ingestion_pipeline

    def patched_run_pipeline(repo_id):
        return original_run_pipeline(
            repo_id,
            session_factory=test_session_local,
            settings=test_settings,
        )

    monkeypatch.setattr(ingestion_service, "run_ingestion_pipeline", patched_run_pipeline)

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.clear()


def test_submit_invalid_url_rejected(repo_test_client: TestClient) -> None:
    """Invalid or SSRF URLs fail with 422."""
    resp = repo_test_client.post(
        "/api/v1/repositories",
        json={"url": "http://127.0.0.1/evil/repo"},
    )
    assert resp.status_code == 422


def test_repository_ingestion_lifecycle_and_file_access(repo_test_client: TestClient) -> None:
    """Submitting a valid repo runs ingestion, tracks commit/files, and protects file reads."""
    create_resp = repo_test_client.post(
        "/api/v1/repositories",
        json={"url": "https://github.com/octocat/sample-app"},
    )
    assert create_resp.status_code == 202
    created = create_resp.json()
    repo_id = created["id"]
    assert created["full_name"] == "octocat/sample-app"

    # Duplicate submission returns 409 Conflict.
    dup_resp = repo_test_client.post(
        "/api/v1/repositories",
        json={"url": "https://github.com/octocat/sample-app.git"},
    )
    assert dup_resp.status_code == 409

    detail_resp = repo_test_client.get(f"/api/v1/repositories/{repo_id}")
    assert detail_resp.status_code == 200
    detail = detail_resp.json()
    assert detail["analysis_status"] == "ready"
    assert detail["analyzed_commit_sha"] == "deadbeef1234567890"
    assert detail["total_files"] == 2
    assert detail["ignored_files_count"] == 1
    assert detail["language_breakdown"] == {"Python": 1, "Markdown": 1}

    # Tracked files only
    files_resp = repo_test_client.get(f"/api/v1/repositories/{repo_id}/files")
    assert files_resp.status_code == 200
    assert files_resp.json()["total"] == 2

    # Including ignored files
    all_files_resp = repo_test_client.get(
        f"/api/v1/repositories/{repo_id}/files?include_ignored=true"
    )
    assert all_files_resp.status_code == 200
    assert all_files_resp.json()["total"] == 3

    # Safe file read
    content_resp = repo_test_client.get(
        f"/api/v1/repositories/{repo_id}/files/content",
        params={"path": "app.py"},
    )
    assert content_resp.status_code == 200
    assert "def greet():" in content_resp.json()["content"]

    # Path traversal blocked
    traversal_resp = repo_test_client.get(
        f"/api/v1/repositories/{repo_id}/files/content",
        params={"path": "../../etc/passwd"},
    )
    assert traversal_resp.status_code == 400

    # Ignored file read blocked
    ignored_resp = repo_test_client.get(
        f"/api/v1/repositories/{repo_id}/files/content",
        params={"path": "package-lock.json"},
    )
    assert ignored_resp.status_code == 422

    # Re-analyze works cleanly
    reanalyze_resp = repo_test_client.post(f"/api/v1/repositories/{repo_id}/reanalyze")
    assert reanalyze_resp.status_code == 202

    # Delete removes repository and workspace
    delete_resp = repo_test_client.delete(f"/api/v1/repositories/{repo_id}")
    assert delete_resp.status_code == 204
    assert repo_test_client.get(f"/api/v1/repositories/{repo_id}").status_code == 404
