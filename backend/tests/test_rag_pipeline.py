"""Unit tests for Phase 5 code-aware chunking, hybrid retrieval, and citation grounding."""

import json
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.models import Base
from app.models.code_graph import CodeRelationship, CodeSymbol
from app.models.repository import Repository, RepositoryFile
from app.modules.rag.chunker import chunk_repository_file
from app.modules.rag.generator import (
    GroqConfigurationError,
    clean_plain_text_answer,
    generate_grounded_answer,
)
from app.modules.rag.indexer import index_repository_for_rag
from app.modules.rag.retriever import retrieve_hybrid_context


class DeterministicTestEmbedder:
    """Fast 768-dim deterministic embedder mapping domain keywords to distinct axes."""

    def embed_texts(self, texts: list[str], batch_size: int = 16) -> list[list[float]]:
        return [self.embed_query(text) for text in texts]

    def embed_query(self, query: str) -> list[float]:
        vec = [0.0] * 768
        q = query.lower()
        if "jwt" in q or "token" in q or "auth" in q:
            vec[0] = 1.0
        if "login" in q or "route" in q:
            vec[1] = 1.0
        if "database" in q or "postgres" in q:
            vec[2] = 1.0
        if sum(vec) == 0.0:
            vec[3] = 1.0
        return vec


def test_code_aware_chunker_preserves_symbols_and_line_numbers() -> None:
    """Chunker splits along AST symbols, handles large blocks, and tags doc files."""
    file_id = uuid4()
    source = (
        "import os\n\n"
        "def verify_jwt(token: str) -> bool:\n"
        "    return bool(token)\n\n"
        "def huge_func() -> int:\n"
        + "\n".join(f"    x_{i} = {i}" for i in range(95))
        + "\n    return 1\n"
    )
    sym1 = CodeSymbol(
        id=uuid4(),
        repository_id=uuid4(),
        file_id=file_id,
        symbol_type="function",
        name="verify_jwt",
        qualified_name="app/auth.py::verify_jwt",
        start_line=3,
        end_line=4,
        signature="def verify_jwt(token: str) -> bool",
    )
    sym2 = CodeSymbol(
        id=uuid4(),
        repository_id=sym1.repository_id,
        file_id=file_id,
        symbol_type="function",
        name="huge_func",
        qualified_name="app/auth.py::huge_func",
        start_line=6,
        end_line=102,
        signature="def huge_func() -> int",
    )

    chunks = chunk_repository_file(
        file_id=file_id,
        file_path="app/auth.py",
        language="Python",
        source_text=source,
        symbols=[sym1, sym2],
    )
    assert any(c.symbol_id == sym1.id and c.start_line == 3 and c.end_line == 4 for c in chunks)
    # Huge function should be split into multiple overlapping windows.
    huge_windows = [c for c in chunks if c.symbol_id == sym2.id]
    assert len(huge_windows) >= 2
    assert huge_windows[0].start_line == 6
    assert huge_windows[-1].end_line == 102
    assert all(c.chunk_type == "code" for c in chunks)

    doc_chunks = chunk_repository_file(
        file_id=uuid4(),
        file_path="README.md",
        language="Markdown",
        source_text="# RepoLens\n\nArchitecture guide.\n",
        symbols=[],
    )
    assert len(doc_chunks) == 1
    assert doc_chunks[0].chunk_type == "documentation"

    # Dense single-line file must be split under MAX_CHUNK_CHARS so embedder never OOMs.
    from app.modules.rag.chunker import MAX_CHUNK_CHARS

    long_line = "x" * (MAX_CHUNK_CHARS * 3)
    dense_chunks = chunk_repository_file(
        file_id=uuid4(),
        file_path="data/dense.json",
        language="JSON",
        source_text=long_line,
        symbols=[],
    )
    assert len(dense_chunks) >= 3
    assert all(len(c.content) <= MAX_CHUNK_CHARS for c in dense_chunks)


def test_hybrid_retriever_merges_semantic_keyword_and_graph_neighbors(tmp_path) -> None:
    """Indexing + hybrid retrieval combines semantic, keyword, and graph-neighbor chunks."""
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)

    workspace = tmp_path / "repo"
    (workspace / "app").mkdir(parents=True)
    auth_code = "def verify_jwt(token: str) -> bool:\n    return token.startswith('jwt_')\n"
    route_code = (
        "from app.auth import verify_jwt\n\n"
        "def login_handler(token: str) -> bool:\n"
        "    return verify_jwt(token)\n"
    )
    db_code = "def connect_postgres() -> None:\n    pass\n"

    (workspace / "app" / "auth.py").write_text(auth_code, encoding="utf-8")
    (workspace / "app" / "routes.py").write_text(route_code, encoding="utf-8")
    (workspace / "app" / "db.py").write_text(db_code, encoding="utf-8")

    with SessionLocal() as db:
        repo = Repository(
            owner="octocat",
            name="rag-demo",
            full_name="octocat/rag-demo",
            url="https://github.com/octocat/rag-demo",
            default_branch="main",
            analysis_status="ready",
        )
        db.add(repo)
        db.flush()

        f_auth = RepositoryFile(
            repository_id=repo.id,
            file_path="app/auth.py",
            file_name="auth.py",
            extension=".py",
            language="Python",
            size_bytes=len(auth_code),
            line_count=2,
            is_ignored=False,
        )
        f_routes = RepositoryFile(
            repository_id=repo.id,
            file_path="app/routes.py",
            file_name="routes.py",
            extension=".py",
            language="Python",
            size_bytes=len(route_code),
            line_count=4,
            is_ignored=False,
        )
        f_db = RepositoryFile(
            repository_id=repo.id,
            file_path="app/db.py",
            file_name="db.py",
            extension=".py",
            language="Python",
            size_bytes=len(db_code),
            line_count=2,
            is_ignored=False,
        )
        db.add_all([f_auth, f_routes, f_db])
        db.flush()

        s_verify = CodeSymbol(
            repository_id=repo.id,
            file_id=f_auth.id,
            symbol_type="function",
            name="verify_jwt",
            qualified_name="app/auth.py::verify_jwt",
            start_line=1,
            end_line=2,
        )
        s_login = CodeSymbol(
            repository_id=repo.id,
            file_id=f_routes.id,
            symbol_type="function",
            name="login_handler",
            qualified_name="app/routes.py::login_handler",
            start_line=3,
            end_line=4,
        )
        db.add_all([s_verify, s_login])
        db.flush()

        db.add(
            CodeRelationship(
                repository_id=repo.id,
                source_symbol_id=s_login.id,
                target_symbol_id=s_verify.id,
                relationship_type="calls",
                confidence_level="statically_confirmed",
                is_async=False,
                call_site_file_id=f_routes.id,
                call_site_line=4,
            )
        )
        db.commit()

        embedder = DeterministicTestEmbedder()
        chunk_count = index_repository_for_rag(
            db,
            repo,
            workspace_dir=workspace,
            settings=Settings(_env_file=None),
            embedder=embedder,
        )
        assert chunk_count >= 3

        result = retrieve_hybrid_context(
            db,
            repo.id,
            "Where is jwt validated?",
            top_k=2,
            max_context_chunks=5,
            embedder=embedder,
        )
        paths = [c.file_path for c in result.chunks]
        assert "app/auth.py" in paths
        assert len(result.graph_edges) == 1
        assert result.graph_edges[0].confidence_level == "statically_confirmed"


def test_generator_filters_fabricated_citations_and_requires_api_key() -> None:
    """Generator drops hallucinated file citations and raises if GROQ_API_KEY is missing."""
    retrieval = retrieve_hybrid_context.__annotations__  # unused placeholder check
    _ = retrieval
    fake_chunk = SimpleNamespace(
        chunk_id=uuid4(),
        file_id=uuid4(),
        file_path="app/auth.py",
        symbol_id=None,
        symbol_qualified_name="app/auth.py::verify_jwt",
        chunk_type="code",
        start_line=1,
        end_line=2,
        content="def verify_jwt(token): return True",
        score=0.5,
        retrieval_sources=["semantic"],
    )
    from app.modules.rag.retriever import HybridRetrievalResult

    hybrid = HybridRetrievalResult(chunks=[fake_chunk], graph_edges=[])

    with pytest.raises(GroqConfigurationError):
        generate_grounded_answer(
            repo_full_name="octocat/demo",
            question="How does auth work?",
            retrieval=hybrid,
            settings=Settings(_env_file=None, groq_api_key=""),
        )

    class FakeCompletions:
        def create(self, **_kwargs):
            payload = (
                '{"answer": "Token checks happen in app/auth.py:L1-L2.", '
                '"citations": ['
                '{"file_path": "app/auth.py", "start_line": 1, "end_line": 2}, '
                '{"file_path": "hallucinated/ghost.py", "start_line": 99, "end_line": 100}'
                "]}"
            )
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content=payload))]
            )

    fake_groq = SimpleNamespace(chat=SimpleNamespace(completions=FakeCompletions()))
    grounded = generate_grounded_answer(
        repo_full_name="octocat/demo",
        question="How does auth work?",
        retrieval=hybrid,
        settings=Settings(_env_file=None, groq_api_key="test-key"),
        groq_client=fake_groq,
    )
    assert len(grounded.citations) == 1
    assert grounded.citations[0].file_path == "app/auth.py"


def test_generator_falls_back_when_configured_model_not_found() -> None:
    """Generator selects an available account model if configured model returns model_not_found."""
    fake_chunk = SimpleNamespace(
        chunk_id=uuid4(),
        file_id=uuid4(),
        file_path="app/auth.py",
        symbol_id=None,
        symbol_qualified_name="app/auth.py::verify_jwt",
        chunk_type="code",
        start_line=1,
        end_line=2,
        content="def verify_jwt(token): return True",
        score=0.5,
        retrieval_sources=["semantic"],
    )
    from app.modules.rag.retriever import HybridRetrievalResult

    hybrid = HybridRetrievalResult(chunks=[fake_chunk], graph_edges=[])

    class FallbackCompletions:
        def create(self, **kwargs):
            if kwargs["model"] == "unavailable-model":
                raise RuntimeError("Error code: 404 - {'error': {'code': 'model_not_found'}}")
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(
                            content='{"answer": "Verified.", "citations": []}'
                        )
                    )
                ]
            )

    class FakeModels:
        def list(self):
            return SimpleNamespace(
                data=[
                    SimpleNamespace(id="whisper-large-v3"),
                    SimpleNamespace(id="openai/gpt-oss-120b"),
                ]
            )

    fake_groq = SimpleNamespace(
        chat=SimpleNamespace(completions=FallbackCompletions()),
        models=FakeModels(),
    )
    grounded = generate_grounded_answer(
        repo_full_name="octocat/demo",
        question="How does auth work?",
        retrieval=hybrid,
        settings=Settings(_env_file=None, groq_api_key="test-key", groq_model="unavailable-model"),
        groq_client=fake_groq,
    )
    assert grounded.model == "openai/gpt-oss-120b"
    assert grounded.answer == "Verified."


def test_generator_falls_back_to_google_ai_studio_when_groq_fails() -> None:
    """Generator falls back to Gemini free model when Groq fails or rate-limits."""
    fake_chunk = SimpleNamespace(
        chunk_id=uuid4(),
        file_id=uuid4(),
        file_path="app/auth.py",
        symbol_id=None,
        symbol_qualified_name="app/auth.py::verify_jwt",
        chunk_type="code",
        start_line=1,
        end_line=2,
        content="def verify_jwt(token): return True",
        score=0.5,
        retrieval_sources=["semantic"],
    )
    from app.modules.rag.retriever import HybridRetrievalResult

    hybrid = HybridRetrievalResult(chunks=[fake_chunk], graph_edges=[])

    class FailingCompletions:
        def create(self, **_kwargs):
            raise RuntimeError("Rate limit 429")

    failing_groq = SimpleNamespace(chat=SimpleNamespace(completions=FailingCompletions()))

    def gemini_handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["x-goog-api-key"] == "gemini-test-key"
        body = json.loads(request.content.decode("utf-8"))
        assert "systemInstruction" in body
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": json.dumps(
                                        {
                                            "answer": "Handled in app/auth.py:L1-L2.",
                                            "citations": [
                                                {
                                                    "file_path": "app/auth.py",
                                                    "start_line": 1,
                                                    "end_line": 2,
                                                }
                                            ],
                                        }
                                    )
                                }
                            ]
                        }
                    }
                ]
            },
        )

    grounded = generate_grounded_answer(
        repo_full_name="octocat/demo",
        question="How does auth work?",
        retrieval=hybrid,
        settings=Settings(
            _env_file=None,
            groq_api_key="groq-test-key",
            gemini_api_key="gemini-test-key",
            gemini_fallback_model="gemini-2.5-flash",
        ),
        groq_client=failing_groq,
        gemini_transport=httpx.MockTransport(gemini_handler),
    )
    assert grounded.model == "gemini-2.5-flash"
    assert grounded.answer == "Handled in app/auth.py:L1-L2."
    assert len(grounded.citations) == 1
    assert grounded.citations[0].file_path == "app/auth.py"


def test_clean_plain_text_answer_removes_markdown_stars_and_inline_brackets() -> None:
    """Answer sanitizer strips **stars**, *bullets*, backticks, hashes, and 【tags】."""
    raw = (
        "## Overview\n"
        "1. **Server start-up** – `backend/index.js` mounts routes【backend/index.js:L1-L54】.\n"
        "* Check `app/__init__.py` for *module* exports.\n"
        "Flow: **HTTP → Route → JSON**"
    )
    cleaned = clean_plain_text_answer(raw)
    assert "**" not in cleaned
    assert "`" not in cleaned
    assert "【" not in cleaned
    assert "##" not in cleaned
    assert "Server start-up" in cleaned
    assert "backend/index.js" in cleaned
    assert "app/__init__.py" in cleaned
    assert "- Check app/__init__.py for module exports." in cleaned
    assert "Flow: HTTP → Route → JSON" in cleaned
