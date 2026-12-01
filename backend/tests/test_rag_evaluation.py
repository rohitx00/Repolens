"""Phase 7 RAG retrieval quality, citation grounding, and task-impact evaluation tests."""

from pathlib import Path
from uuid import uuid4

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.models import Base
from app.models.repository import Repository, RepositoryFile
from app.modules.analysis.service import run_static_analysis_for_repo
from app.modules.contribution.impact_analyzer import analyze_contribution_task
from app.modules.ingestion.file_scanner import scan_repository_directory
from app.modules.rag.evaluator import RetrievalBenchmarkCase, evaluate_retrieval_and_grounding
from app.modules.rag.indexer import index_repository_for_rag


class BenchmarkDomainEmbedder:
    """Deterministic multi-concept embedder representing code/doc semantics offline."""

    def embed_texts(self, texts: list[str], batch_size: int = 16) -> list[list[float]]:
        return [self.embed_query(text) for text in texts]

    def embed_query(self, query: str) -> list[float]:
        vec = [0.0] * 768
        q = query.lower()
        concepts = (
            ("jwt", "token", "signature", "expiry"),
            ("login", "authenticate", "session", "route"),
            ("invoice", "billing", "payment", "charge"),
            ("architecture", "overview", "onboarding", "contributing"),
        )
        for idx, words in enumerate(concepts):
            if any(word in q for word in words):
                vec[idx] = 1.0
        if sum(vec) == 0.0:
            vec[10] = 1.0
        return vec


def test_rag_retrieval_grounding_and_impact_evaluation(tmp_path: Path) -> None:
    """Benchmark hybrid retrieval Recall@K, MRR, citation validity, and task impact mapping."""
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

    work_root = tmp_path / "workspaces"
    repo_id = uuid4()
    repo_dir = work_root / str(repo_id)
    (repo_dir / "app" / "auth").mkdir(parents=True, exist_ok=True)
    (repo_dir / "app" / "api").mkdir(parents=True, exist_ok=True)
    (repo_dir / "app" / "billing").mkdir(parents=True, exist_ok=True)
    (repo_dir / "tests").mkdir(parents=True, exist_ok=True)

    (repo_dir / "app" / "auth" / "jwt_helper.py").write_text(
        "def verify_jwt_signature(token: str) -> bool:\n"
        "    return token.startswith('jwt_')\n",
        encoding="utf-8",
    )
    (repo_dir / "app" / "api" / "login_endpoint.py").write_text(
        "from app.auth.jwt_helper import verify_jwt_signature\n\n"
        "def handle_login(token: str) -> dict[str, bool]:\n"
        "    return {'ok': verify_jwt_signature(token)}\n",
        encoding="utf-8",
    )
    (repo_dir / "app" / "billing" / "invoice_service.py").write_text(
        "def calculate_invoice_total(amount_cents: int, tax_rate: float) -> int:\n"
        "    return int(amount_cents * (1.0 + tax_rate))\n",
        encoding="utf-8",
    )
    (repo_dir / "ARCHITECTURE.md").write_text(
        "# System Architecture\n\nOnboarding guide and module overview.\n",
        encoding="utf-8",
    )
    (repo_dir / "tests" / "test_jwt_helper.py").write_text(
        "from app.auth.jwt_helper import verify_jwt_signature\n\n"
        "def test_valid_jwt_signature():\n"
        "    assert verify_jwt_signature('jwt_ok')\n",
        encoding="utf-8",
    )

    scan = scan_repository_directory(
        repo_dir,
        max_file_size_kb=512,
        max_repo_size_mb=50,
        max_files_per_repo=200,
    )
    settings = Settings(_env_file=None, repos_work_dir=str(work_root))
    embedder = BenchmarkDomainEmbedder()

    with db_factory() as db:
        repo = Repository(
            id=repo_id,
            owner="acme",
            name="eval-repo",
            full_name="acme/eval-repo",
            url="https://github.com/acme/eval-repo",
            analysis_status="ready",
        )
        db.add(repo)
        db.flush()
        for item in scan.files:
            db.add(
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
            )
        db.commit()

        run_static_analysis_for_repo(db, repo, workspace_dir=repo_dir, settings=settings)
        chunk_count = index_repository_for_rag(
            db,
            repo,
            workspace_dir=repo_dir,
            settings=settings,
            embedder=embedder,
        )
        assert chunk_count >= 5

        benchmark = [
            RetrievalBenchmarkCase(
                query="How does verify_jwt_signature validate a token?",
                expected_files=("app/auth/jwt_helper.py",),
            ),
            RetrievalBenchmarkCase(
                query="Which login endpoint calls JWT authentication?",
                expected_files=("app/api/login_endpoint.py",),
            ),
            RetrievalBenchmarkCase(
                query="Where are invoice billing totals and tax calculated?",
                expected_files=("app/billing/invoice_service.py",),
            ),
            RetrievalBenchmarkCase(
                query="Summarize onboarding architecture documentation",
                expected_files=("ARCHITECTURE.md",),
            ),
        ]

        report = evaluate_retrieval_and_grounding(
            db,
            repo.id,
            benchmark,
            top_k=3,
            settings=settings,
            embedder=embedder,
        )
        assert report.case_count == 4
        assert report.recall_at_k >= 0.85
        assert report.mean_reciprocal_rank >= 0.75
        assert report.citation_validity_rate == 1.0
        assert report.avg_graph_edges > 0.0

        impact = analyze_contribution_task(
            db,
            repo,
            "Fix verify_jwt_signature expiration bug in login authentication",
            settings=settings,
            embedder=embedder,
        )
        relevant_paths = {f.file_path for f in impact.relevant_files}
        test_paths = {t.file_path for t in impact.related_tests}
        assert "app/auth/jwt_helper.py" in relevant_paths
        assert "tests/test_jwt_helper.py" in test_paths
