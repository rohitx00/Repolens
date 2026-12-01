"""Integration tests for Phase 8 Code Quality & Refactoring Advisor endpoints."""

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
from app.modules.quality import advisor, analyzer


@pytest.fixture
def quality_client(tmp_path: Path, monkeypatch) -> Generator[TestClient, None, None]:
    """Seed a sample repository with complexity, circular imports, and unused helpers."""
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(bind=engine)
    session_local = sessionmaker(
        bind=engine,
        autocommit=False,
        autoflush=False,
        expire_on_commit=False,
    )
    test_settings = Settings(_env_file=None, repos_work_dir=str(tmp_path / "workspaces"))

    def override_get_db() -> Generator[Session, None, None]:
        db = session_local()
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
            description="Quality advisor fixture repo",
            default_branch="main",
            primary_language="Python",
            size_kb=25,
            is_private=False,
        )

    def fake_clone(_url: str, _branch: str, target_dir: Path, **_kwargs) -> ClonedRepository:
        (target_dir / "app").mkdir(parents=True, exist_ok=True)
        (target_dir / "app" / "__init__.py").write_text("", encoding="utf-8")
        # Circular import pair: mod_a <-> mod_b
        (target_dir / "app" / "mod_a.py").write_text(
            "from app.mod_b import helper_b\n\n"
            "def entry_a(flag: int) -> int:\n"
            "    if flag > 0:\n"
            "        if flag > 10:\n"
            "            for i in range(flag):\n"
            "                if i % 2 == 0:\n"
            "                    return helper_b(i)\n"
            "    elif flag == 0:\n"
            "        return 0\n"
            "    else:\n"
            "        return -1\n"
            "    return helper_b(1)\n",
            encoding="utf-8",
        )
        (target_dir / "app" / "mod_b.py").write_text(
            "from app.mod_a import entry_a\n\n"
            "def helper_b(val: int) -> int:\n"
            '    """Return incremented value."""\n'
            "    return val + 1\n\n"
            "def unused_legacy_helper() -> str:\n"
            "    return 'unused'\n",
            encoding="utf-8",
        )
        return ClonedRepository(work_dir=target_dir, commit_sha="cafe1234beef")

    monkeypatch.setattr(ingestion_service, "fetch_github_repo_metadata", fake_fetch_metadata)
    monkeypatch.setattr(ingestion_service, "clone_public_repository", fake_clone)
    monkeypatch.setattr(ingestion_service, "get_settings", lambda: test_settings)
    monkeypatch.setattr(analysis_service, "get_settings", lambda: test_settings)
    monkeypatch.setattr(analyzer, "get_settings", lambda: test_settings)
    monkeypatch.setattr(advisor, "get_settings", lambda: test_settings)
    monkeypatch.setattr(
        ingestion_service,
        "run_ingestion_pipeline",
        lambda repo_id: _original_pipeline(
            repo_id,
            session_factory=session_local,
            settings=test_settings,
        ),
    )

    _original_pipeline = _PIPELINE_BACKUP
    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


_PIPELINE_BACKUP = ingestion_service.run_ingestion_pipeline


def test_quality_overview_and_refactor_plan_lifecycle(quality_client: TestClient) -> None:
    """Quality endpoints score codebase, detect cycles/hotspots/dead-code, and build plans."""
    submit_res = quality_client.post(
        "/api/v1/repositories",
        json={"url": "https://github.com/octocat/quality-demo"},
    )
    assert submit_res.status_code == 202
    repo_id = submit_res.json()["id"]

    overview_res = quality_client.get(f"/api/v1/repositories/{repo_id}/quality/overview")
    assert overview_res.status_code == 200
    overview = overview_res.json()

    assert 0 <= overview["quality_score"] <= 100
    assert overview["grade"] in {"A", "B", "C", "D", "F"}
    assert overview["circular_import_count"] >= 1
    assert overview["analyzed_code_files"] == 3  # __init__.py, mod_a.py, mod_b.py

    smell_types = {s["smell_type"] for s in overview["coupling_smells"]}
    assert "circular_import" in smell_types

    hotspot_names = {h["name"] for h in overview["complexity_hotspots"]}
    assert "entry_a" in hotspot_names
    entry_hotspot = next(h for h in overview["complexity_hotspots"] if h["name"] == "entry_a")
    assert entry_hotspot["branch_count"] >= 5

    dead_names = {d["name"] for d in overview["dead_code_candidates"]}
    assert "unused_legacy_helper" in dead_names

    # Generate refactor plan for complexity hotspot entry_a.
    plan_res = quality_client.post(
        f"/api/v1/repositories/{repo_id}/quality/refactor-plan",
        json={
            "symbol_id": entry_hotspot["symbol_id"],
            "goal": "Reduce nested conditionals",
        },
    )
    assert plan_res.status_code == 200
    plan = plan_res.json()
    assert plan["target_file_path"] == "app/mod_a.py"
    assert plan["target_symbol_name"] == "entry_a"
    assert "**" not in plan["summary"]
    assert all("**" not in step for step in plan["refactor_steps"])
    assert len(plan["refactor_steps"]) >= 2

    # Missing target yields 404; empty payload yields 422.
    bad_payload = quality_client.post(
        f"/api/v1/repositories/{repo_id}/quality/refactor-plan",
        json={},
    )
    assert bad_payload.status_code == 422

    missing_target = quality_client.post(
        f"/api/v1/repositories/{repo_id}/quality/refactor-plan",
        json={"file_path": "app/nonexistent.py"},
    )
    assert missing_target.status_code == 404
