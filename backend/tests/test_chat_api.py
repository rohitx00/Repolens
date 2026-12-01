"""Integration tests for Phase 5 RAG indexing and codebase chat API endpoints."""

from collections.abc import Generator
from pathlib import Path
from types import SimpleNamespace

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
from app.modules.rag import indexer as rag_indexer
from app.modules.rag import service as rag_service
from tests.test_rag_pipeline import DeterministicTestEmbedder


@pytest.fixture
def chat_test_client(tmp_path: Path, monkeypatch) -> Generator[TestClient, None, None]:
    """Provide a TestClient wired with isolated DB, mocked clone, Jina stub, and Groq stub."""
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
        groq_api_key="test-groq-key",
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
            description="RAG chat test repo",
            default_branch="main",
            primary_language="Python",
            size_kb=25,
            is_private=False,
        )

    def fake_clone(_url: str, _branch: str, target_dir: Path, **_kwargs) -> ClonedRepository:
        (target_dir / "app").mkdir(parents=True, exist_ok=True)
        (target_dir / "app" / "auth.py").write_text(
            "def validate_jwt(token: str) -> bool:\n"
            "    return token.startswith('Bearer ')\n",
            encoding="utf-8",
        )
        return ClonedRepository(work_dir=target_dir, commit_sha="a1b2c3d4e5f6")

    fake_embedder = DeterministicTestEmbedder()

    class FakeCompletions:
        def create(self, **_kwargs):
            payload = (
                '{"answer": "JWT validation is handled in `app/auth.py:L1-L2` via `validate_jwt`.",'
                ' "citations": [{"file_path": "app/auth.py", "start_line": 1, "end_line": 2,'
                ' "symbol_name": "validate_jwt", "reason": "Checks Bearer prefix"}]}'
            )
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content=payload))]
            )

    fake_groq = SimpleNamespace(chat=SimpleNamespace(completions=FakeCompletions()))

    monkeypatch.setattr(ingestion_service, "fetch_github_repo_metadata", fake_fetch_metadata)
    monkeypatch.setattr(ingestion_service, "clone_public_repository", fake_clone)
    monkeypatch.setattr(ingestion_service, "get_settings", lambda: test_settings)
    monkeypatch.setattr(analysis_service, "get_settings", lambda: test_settings)
    monkeypatch.setattr(rag_indexer, "get_settings", lambda: test_settings)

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

    orig_index_job = rag_indexer.run_rag_indexing_job
    monkeypatch.setattr(
        rag_indexer,
        "run_rag_indexing_job",
        lambda repo_id: orig_index_job(
            repo_id,
            session_factory=test_session_local,
            settings=test_settings,
            embedder=fake_embedder,
        ),
    )

    orig_ask = rag_service.ask_repository_question
    monkeypatch.setattr(
        "app.api.v1.chat.ask_repository_question",
        lambda db, repo, session, question: orig_ask(
            db,
            repo,
            session,
            question,
            settings=test_settings,
            embedder=fake_embedder,
            groq_client=fake_groq,
        ),
    )
    monkeypatch.setattr("app.api.v1.chat.get_settings", lambda: test_settings)

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.clear()


def test_rag_indexing_and_chat_session_lifecycle(chat_test_client: TestClient) -> None:
    """Chat requires RAG index first, then answers with validated citations and history."""
    create_resp = chat_test_client.post(
        "/api/v1/repositories",
        json={"url": "https://github.com/octocat/chat-demo"},
    )
    assert create_resp.status_code == 202
    repo_id = create_resp.json()["id"]

    # Initially not indexed
    status_before = chat_test_client.get(f"/api/v1/repositories/{repo_id}/rag-status").json()
    assert status_before["ready"] is False
    assert status_before["indexed_chunks"] == 0
    assert status_before["groq_configured"] is True

    # Create chat session
    session_resp = chat_test_client.post(
        f"/api/v1/repositories/{repo_id}/chat/sessions",
        json={},
    )
    assert session_resp.status_code == 201
    session_id = session_resp.json()["id"]

    # Asking before indexing returns 409 Conflict
    unindexed_resp = chat_test_client.post(
        f"/api/v1/repositories/{repo_id}/chat/sessions/{session_id}/messages",
        json={"question": "Where is JWT validated?"},
    )
    assert unindexed_resp.status_code == 409

    # Index repository for RAG
    index_resp = chat_test_client.post(f"/api/v1/repositories/{repo_id}/index-rag")
    assert index_resp.status_code == 202

    status_after = chat_test_client.get(f"/api/v1/repositories/{repo_id}/rag-status").json()
    assert status_after["ready"] is True
    assert status_after["indexed_chunks"] >= 1

    # Ask question -> returns grounded answer + citations + snippets
    msg_resp = chat_test_client.post(
        f"/api/v1/repositories/{repo_id}/chat/sessions/{session_id}/messages",
        json={"question": "Where is JWT validated?"},
    )
    assert msg_resp.status_code == 201
    turn = msg_resp.json()
    assert "validate_jwt" in turn["assistant_message"]["content"]
    assert turn["assistant_message"]["citations"][0]["file_path"] == "app/auth.py"
    assert len(turn["retrieved_snippets"]) >= 1

    # History persisted and session auto-titled
    history_resp = chat_test_client.get(
        f"/api/v1/repositories/{repo_id}/chat/sessions/{session_id}"
    )
    assert history_resp.status_code == 200
    history = history_resp.json()
    assert history["session"]["title"] == "Where is JWT validated?"
    assert len(history["messages"]) == 2

    # Delete session cleanly
    del_resp = chat_test_client.delete(
        f"/api/v1/repositories/{repo_id}/chat/sessions/{session_id}"
    )
    assert del_resp.status_code == 204
