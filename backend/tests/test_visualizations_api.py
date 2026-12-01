"""Tests for Phase 4 /tree, /architecture, and /execution-flow visualization endpoints."""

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
def viz_test_client(tmp_path: Path, monkeypatch) -> Generator[TestClient, None, None]:
    """Provide a TestClient seeded with a multi-module repo containing sync/async/shared calls."""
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
            description="Multi-module viz demo",
            default_branch="main",
            primary_language="Python",
            size_kb=30,
            is_private=False,
        )

    def fake_clone(_url: str, _branch: str, target_dir: Path, **_kwargs) -> ClonedRepository:
        (target_dir / "app" / "api").mkdir(parents=True, exist_ok=True)
        (target_dir / "app" / "services").mkdir(parents=True, exist_ok=True)
        (target_dir / "app" / "__init__.py").write_text("", encoding="utf-8")
        (target_dir / "app" / "api" / "__init__.py").write_text("", encoding="utf-8")
        (target_dir / "app" / "services" / "__init__.py").write_text("", encoding="utf-8")

        (target_dir / "app" / "services" / "auth_service.py").write_text(
            "def validate_token(token: str) -> bool:\n"
            "    return bool(token)\n\n"
            "async def publish_audit_event(user_id: str) -> None:\n"
            "    return None\n\n"
            "async def authenticate_user(token: str) -> bool:\n"
            "    ok = validate_token(token)\n"
            "    await publish_audit_event('u1')\n"
            "    return ok\n",
            encoding="utf-8",
        )
        (target_dir / "app" / "api" / "login_route.py").write_text(
            "from app.services.auth_service import authenticate_user, validate_token\n\n"
            "@router.post('/login')\n"
            "async def login(token: str):\n"
            "    pre = validate_token(token)\n"
            "    return await authenticate_user(token) if pre else False\n",
            encoding="utf-8",
        )
        return ClonedRepository(work_dir=target_dir, commit_sha="1234abcd5678ef90")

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

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.clear()


def test_tree_architecture_and_execution_flow_endpoints(viz_test_client: TestClient) -> None:
    """Tree, architecture, and execution-flow endpoints handle multi-module & async flows."""
    create_resp = viz_test_client.post(
        "/api/v1/repositories",
        json={"url": "https://github.com/octocat/viz-demo"},
    )
    assert create_resp.status_code == 202
    repo_id = create_resp.json()["id"]

    # 1. Repository tree
    tree_resp = viz_test_client.get(f"/api/v1/repositories/{repo_id}/tree")
    assert tree_resp.status_code == 200
    tree_items = tree_resp.json()["items"]
    assert tree_items[0]["node_type"] == "folder"
    assert tree_items[0]["name"] == "app"

    # 2. Architecture modules & cross-module edges
    arch_resp = viz_test_client.get(f"/api/v1/repositories/{repo_id}/architecture")
    assert arch_resp.status_code == 200
    arch = arch_resp.json()
    mod_keys = {m["module_key"] for m in arch["modules"]}
    assert {"app/api", "app/services"} <= mod_keys
    assert any(
        e["source_module"] == "app/api" and e["target_module"] == "app/services"
        for e in arch["edges"]
    )

    # 3. Execution flow from login endpoint
    symbols_resp = viz_test_client.get(
        f"/api/v1/repositories/{repo_id}/symbols",
        params={"symbol_type": "endpoint"},
    )
    login_sym_id = symbols_resp.json()["items"][0]["id"]

    flow_resp = viz_test_client.get(
        f"/api/v1/repositories/{repo_id}/execution-flow",
        params={"symbol_id": login_sym_id},
    )
    assert flow_resp.status_code == 200
    flow = flow_resp.json()

    # Shared callee validate_token is called by both login and authenticate_user
    validate_node = next(
        n for n in flow["nodes"] if n["symbol"]["name"] == "validate_token"
    )
    assert validate_node["is_shared_callee"] is True
    assert validate_node["incoming_count_in_flow"] == 2

    # Sync call produces response return step, whereas await edge does not force return step
    directions = [(s["direction"], s["source_name"], s["target_name"]) for s in flow["steps"]]
    assert ("request", "login", "validate_token") in directions
    assert ("response", "validate_token", "login") in directions
    assert ("request", "authenticate_user", "publish_audit_event") in directions
    assert ("response", "publish_audit_event", "authenticate_user") not in directions

    # Unknown symbol returns 404
    missing_resp = viz_test_client.get(
        f"/api/v1/repositories/{repo_id}/execution-flow",
        params={"symbol_id": "00000000-0000-0000-0000-000000000000"},
    )
    assert missing_resp.status_code == 404
