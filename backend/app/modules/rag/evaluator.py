"""Offline evaluation harness for hybrid RAG retrieval and citation grounding."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.modules.rag.embedder import EmbedderProtocol
from app.modules.rag.generator import _validate_citations
from app.modules.rag.retriever import RetrievedChunk, retrieve_hybrid_context


@dataclass(frozen=True)
class RetrievalBenchmarkCase:
    """Single benchmark query and expected relevant repository file paths."""

    query: str
    expected_files: tuple[str, ...]


@dataclass(frozen=True)
class CaseEvaluationResult:
    """Per-query retrieval and citation-grounding metrics."""

    query: str
    retrieved_files: list[str]
    recall_at_k: float
    reciprocal_rank: float
    graph_edge_count: int
    citation_validity_rate: float


@dataclass(frozen=True)
class RagEvaluationReport:
    """Aggregate evaluation metrics across a retrieval benchmark suite."""

    top_k: int
    case_count: int
    recall_at_k: float
    mean_reciprocal_rank: float
    citation_validity_rate: float
    avg_graph_edges: float
    cases: list[CaseEvaluationResult]


def _unique_ranked_files(chunks: Sequence[RetrievedChunk], limit: int) -> list[str]:
    ranked: list[str] = []
    seen: set[str] = set()
    for chunk in chunks:
        if chunk.file_path not in seen:
            seen.add(chunk.file_path)
            ranked.append(chunk.file_path)
        if len(ranked) >= limit:
            break
    return ranked


def _measure_citation_validity(chunks: list[RetrievedChunk]) -> float:
    """Verify _validate_citations strictly retains grounded citations and drops fabrications."""
    if not chunks:
        return 1.0

    top = chunks[0]
    probe_raw: list[dict[str, Any]] = [
        {
            "file_path": top.file_path,
            "start_line": top.start_line,
            "end_line": top.end_line,
            "symbol_name": top.symbol_qualified_name,
            "reason": "grounded probe",
        },
        {
            "file_path": "nonexistent/fabricated_file.py",
            "start_line": 1,
            "end_line": 10,
            "symbol_name": "fake_fn",
            "reason": "hallucinated file",
        },
    ]
    validated = _validate_citations(probe_raw, chunks)
    if not validated:
        return 0.0

    chunks_by_file: dict[str, tuple[int, int]] = {}
    for chunk in chunks:
        prev = chunks_by_file.get(chunk.file_path)
        if prev is None:
            chunks_by_file[chunk.file_path] = (chunk.start_line, chunk.end_line)
        else:
            chunks_by_file[chunk.file_path] = (
                min(prev[0], chunk.start_line),
                max(prev[1], chunk.end_line),
            )

    valid_count = 0
    for citation in validated:
        bounds = chunks_by_file.get(citation.file_path)
        if bounds is None:
            continue
        if citation.start_line >= 1 and citation.end_line >= citation.start_line:
            valid_count += 1
    return valid_count / len(validated)


def evaluate_retrieval_and_grounding(
    db: Session,
    repo_id: UUID,
    cases: Sequence[RetrievalBenchmarkCase],
    *,
    top_k: int = 5,
    settings: Settings | None = None,
    embedder: EmbedderProtocol | None = None,
) -> RagEvaluationReport:
    """Run hybrid retrieval across benchmark cases and compute Recall@K, MRR, and grounding."""
    if not cases:
        return RagEvaluationReport(
            top_k=top_k,
            case_count=0,
            recall_at_k=0.0,
            mean_reciprocal_rank=0.0,
            citation_validity_rate=1.0,
            avg_graph_edges=0.0,
            cases=[],
        )

    results: list[CaseEvaluationResult] = []
    for case in cases:
        retrieval = retrieve_hybrid_context(
            db,
            repo_id,
            case.query,
            top_k=top_k,
            max_context_chunks=max(top_k, 8),
            settings=settings,
            embedder=embedder,
        )
        ranked_files = _unique_ranked_files(retrieval.chunks, top_k)
        expected_set = set(case.expected_files)
        hits = expected_set.intersection(ranked_files)
        recall = len(hits) / len(expected_set) if expected_set else 1.0

        rr = 0.0
        for idx, file_path in enumerate(ranked_files, start=1):
            if file_path in expected_set:
                rr = 1.0 / idx
                break

        validity = _measure_citation_validity(retrieval.chunks)
        results.append(
            CaseEvaluationResult(
                query=case.query,
                retrieved_files=ranked_files,
                recall_at_k=recall,
                reciprocal_rank=rr,
                graph_edge_count=len(retrieval.graph_edges),
                citation_validity_rate=validity,
            )
        )

    count = len(results)
    return RagEvaluationReport(
        top_k=top_k,
        case_count=count,
        recall_at_k=sum(item.recall_at_k for item in results) / count,
        mean_reciprocal_rank=sum(item.reciprocal_rank for item in results) / count,
        citation_validity_rate=sum(item.citation_validity_rate for item in results) / count,
        avg_graph_edges=sum(item.graph_edge_count for item in results) / count,
        cases=results,
    )
