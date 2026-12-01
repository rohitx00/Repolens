"""Integration tests for Phase 6 Contribution Intelligence endpoints."""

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
from app.modules.contribution import guidelines_analyzer, impact_analyzer
from app.modules.ingestion import service as ingestion_service
from app.modules.ingestion.github_client import GitHubRepoMetadata
from app.modules.ingestion.repo_fetcher import ClonedRepository


@pytest.fixture
def contribution_client(tmp_path: Path, monkeypatch) -> Generator[TestClient, None, None]:
    """Provide a TestClient seeded with docs, app modules, and tests for Phase 6."""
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
            description="Contribution demo repo",
            default_branch="main",
            primary_language="Python",
            size_kb=30,
            is_private=False,
        )

    def fake_clone(_url: str, _branch: str, target_dir: Path, **_kwargs) -> ClonedRepository:
        (target_dir / "app" / "api").mkdir(parents=True, exist_ok=True)
        (target_dir / "app" / "services").mkdir(parents=True, exist_ok=True)
        (target_dir / "tests").mkdir(parents=True, exist_ok=True)

        (target_dir / "CONTRIBUTING.md").write_text(
            "# Contributing Guide\n\nRun tests before opening a PR:\n\n"
            "```bash\npytest -v\nruff check .\n```\n",
            encoding="utf-8",
        )
        (target_dir / "README.md").write_text("# Demo App\n\nSample service.\n", encoding="utf-8")
        (target_dir / "app" / "__init__.py").write_text("", encoding="utf-8")
        (target_dir / "app" / "api" / "__init__.py").write_text("", encoding="utf-8")
        (target_dir / "app" / "services" / "__init__.py").write_text("", encoding="utf-8")
        (target_dir / "app" / "services" / "auth_service.py").write_text(
            "def validate_jwt_expiry(token: str) -> bool:\n"
            "    return bool(token)\n",
            encoding="utf-8",
        )
        (target_dir / "app" / "api" / "login_route.py").write_text(
            "from app.services.auth_service import validate_jwt_expiry\n\n"
            "@router.post('/login')\n"
            "def login(token: str):\n"
            "    return validate_jwt_expiry(token)\n",
            encoding="utf-8",
        )
        (target_dir / "tests" / "test_auth.py").write_text(
            "from app.services.auth_service import validate_jwt_expiry\n\n"
            "def test_jwt_expiry():\n"
            "    assert validate_jwt_expiry('abc')\n",
            encoding="utf-8",
        )
        return ClonedRepository(work_dir=target_dir, commit_sha="feedface1234")

    monkeypatch.setattr(ingestion_service, "fetch_github_repo_metadata", fake_fetch_metadata)
    monkeypatch.setattr(ingestion_service, "clone_public_repository", fake_clone)
    monkeypatch.setattr(ingestion_service, "get_settings", lambda: test_settings)
    monkeypatch.setattr(analysis_service, "get_settings", lambda: test_settings)
    monkeypatch.setattr(guidelines_analyzer, "get_settings", lambda: test_settings)
    monkeypatch.setattr(impact_analyzer, "get_settings", lambda: test_settings)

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

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.clear()


def test_contribution_overview_and_task_impact_analysis(
    contribution_client: TestClient,
) -> None:
    """Overview detects contributing docs/tests and task analysis maps impact & tests."""
    create_resp = contribution_client.post(
        "/api/v1/repositories",
        json={"url": "https://github.com/octocat/contrib-demo"},
    )
    assert create_resp.status_code == 202
    repo_id = create_resp.json()["id"]

    # 1. Contribution Overview
    overview_resp = contribution_client.get(
        f"/api/v1/repositories/{repo_id}/contribution/overview"
    )
    assert overview_resp.status_code == 200
    overview = overview_resp.json()
    assert overview["has_contributing_guide"] is True
    assert overview["guideline_docs"][0]["file_path"] == "CONTRIBUTING.md"
    assert "pytest -v" in overview["reference_commands"]
    assert "tests/test_auth.py" in overview["test_files"]
    assert any(ep["name"] == "login" for ep in overview["starter_entry_points"])

    # 2. Task / Issue Impact Analysis
    task_resp = contribution_client.post(
        f"/api/v1/repositories/{repo_id}/contribution/analyze-task",
        json={"task_description": "Fix jwt expiry validation in auth_service"},
    )
    assert task_resp.status_code == 200
    impact = task_resp.json()

    relevant_paths = [f["file_path"] for f in impact["relevant_files"]]
    assert "app/services/auth_service.py" in relevant_paths

    # Incoming dependent login_route.py calls auth_service.py
    assert any(
        dep["direction"] == "incoming_dependent"
        and dep["source_file_path"] == "app/api/login_route.py"
        and dep["confidence_level"] == "statically_confirmed"
        for dep in impact["affected_dependencies"]
    ), (
        f"affected={impact['affected_dependencies']}, "
        f"relevant={impact['relevant_files']}"
    )

    # Related test discovered via static import/call link
    assert any(
        test["file_path"] == "tests/test_auth.py"
        and test["confidence_level"] == "statically_confirmed"
        for test in impact["related_tests"]
    )
    assert impact["guidance_summary"]
    assert len(impact["suggested_steps"]) >= 1

    # Validation check: short/empty task rejected
    bad_resp = contribution_client.post(
        f"/api/v1/repositories/{repo_id}/contribution/analyze-task",
        json={"task_description": "x"},
    )
    assert bad_resp.status_code == 422
