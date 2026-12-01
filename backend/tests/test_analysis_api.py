"""Integration tests for Phase 3 /analyze, /symbols, and /graph endpoints."""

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
from app.modules.analysis import service as analysis_service
from app.modules.ingestion import service as ingestion_service
from app.modules.ingestion.github_client import GitHubRepoMetadata
from app.modules.ingestion.repo_fetcher import ClonedRepository


@pytest.fixture
def analysis_test_client(tmp_path: Path, monkeypatch) -> Generator[TestClient, None, None]:
    """Provide a TestClient with an isolated DB and multi-file repo for Phase 3 tests."""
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
    test_settings = Settings(_env_file=None, repos_work_dir=str(tmp_path / "workspaces"))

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
            description="Sample multi-file repo",
            default_branch="main",
            primary_language="Python",
            size_kb=30,
            is_private=False,
        )

    def fake_clone(_url: str, _branch: str, target_dir: Path, **_kwargs) -> ClonedRepository:
        (target_dir / "app").mkdir(parents=True, exist_ok=True)
        (target_dir / "app" / "__init__.py").write_text("", encoding="utf-8")
        (target_dir / "app" / "auth.py").write_text(
            "def verify_token(token: str) -> bool:\n    return bool(token)\n",
            encoding="utf-8",
        )
        (target_dir / "app" / "routes.py").write_text(
            "from app.auth import verify_token\n\n"
            "@router.post('/login')\n"
            "async def login(token: str):\n"
            "    return verify_token(token)\n",
            encoding="utf-8",
        )
        return ClonedRepository(work_dir=target_dir, commit_sha="cafebabe12345678")

    monkeypatch.setattr(ingestion_service, "fetch_github_repo_metadata", fake_fetch_metadata)
    monkeypatch.setattr(ingestion_service, "clone_public_repository", fake_clone)
    monkeypatch.setattr(ingestion_service, "get_settings", lambda: test_settings)
    monkeypatch.setattr(analysis_service, "get_settings", lambda: test_settings)

    orig_ingest = ingestion_service.run_ingestion_pipeline
    monkeypatch.setattr(
        ingestion_service,
        "run_ingestion_pipeline",
        lambda repo_id: orig_ingest(
            repo_id,
            session_factory=test_session_local,
            settings=test_settings,
        ),
    )

    orig_analyze = analysis_service.run_static_analysis_job
    monkeypatch.setattr(
        analysis_service,
        "run_static_analysis_job",
        lambda repo_id: orig_analyze(
            repo_id,
            session_factory=test_session_local,
            settings=test_settings,
        ),
    )

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.clear()


def test_static_analysis_symbols_and_graph_endpoints(analysis_test_client: TestClient) -> None:
    """Ingesting a repo parses symbols/edges and exposes /symbols, /symbols/{id}, and /graph."""
    create_resp = analysis_test_client.post(
        "/api/v1/repositories",
        json={"url": "https://github.com/octocat/auth-demo"},
    )
    assert create_resp.status_code == 202
    repo_id = create_resp.json()["id"]

    # Symbols listing & filtering
    symbols_resp = analysis_test_client.get(f"/api/v1/repositories/{repo_id}/symbols")
    assert symbols_resp.status_code == 200
    symbols_data = symbols_resp.json()
    assert symbols_data["total"] >= 5
    assert symbols_data["counts_by_type"]["endpoint"] == 1
    assert symbols_data["counts_by_type"]["function"] == 1

    verify_sym = next(
        s for s in symbols_data["items"] if s["qualified_name"] == "app/auth.py::verify_token"
    )

    # Symbol detail with incoming caller
    detail_resp = analysis_test_client.get(
        f"/api/v1/repositories/{repo_id}/symbols/{verify_sym['id']}"
    )
    assert detail_resp.status_code == 200
    detail_data = detail_resp.json()
    assert len(detail_data["incoming_relationships"]) == 1
    assert detail_data["incoming_relationships"][0]["source_name"] == "login"
    assert detail_data["incoming_relationships"][0]["confidence_level"] == "statically_confirmed"

    # Knowledge graph endpoint
    graph_resp = analysis_test_client.get(f"/api/v1/repositories/{repo_id}/graph")
    assert graph_resp.status_code == 200
    graph = graph_resp.json()
    assert graph["analyzed_commit_sha"] == "cafebabe12345678"
    assert graph["stats"]["total_symbols"] >= 5
    assert graph["stats"]["relationships_by_type"]["imports"] >= 1
    assert graph["stats"]["relationships_by_type"]["calls"] >= 1
    assert graph["stats"]["relationships_by_confidence"]["statically_confirmed"] >= 2

    # On-demand re-analyze endpoint
    reparse_resp = analysis_test_client.post(f"/api/v1/repositories/{repo_id}/analyze")
    assert reparse_resp.status_code == 202
