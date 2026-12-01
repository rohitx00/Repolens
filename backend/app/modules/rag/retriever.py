"""Hybrid retrieval combining pgvector semantic search, PostgreSQL FTS, and code graph."""

import math
import re
from collections import defaultdict
from dataclasses import dataclass, field
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models.code_chunk import CodeChunk
from app.models.code_graph import CodeRelationship, CodeSymbol
from app.models.repository import RepositoryFile
from app.modules.rag.embedder import EmbedderProtocol, get_embedder

_TOKEN_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]{1,}")


@dataclass
class RetrievedChunk:
    """Ranked repository code or documentation chunk returned by hybrid retrieval."""

    chunk_id: UUID
    file_id: UUID
    file_path: str
    symbol_id: UUID | None
    symbol_qualified_name: str | None
    chunk_type: str
    start_line: int
    end_line: int
    content: str
    score: float
    retrieval_sources: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class GraphContextEdge:
    """Code relationship edge accompanying retrieved chunks."""

    source_qualified_name: str
    target_qualified_name: str
    relationship_type: str
    confidence_level: str
    is_async: bool
    call_site_file_path: str | None
    call_site_line: int | None


@dataclass(frozen=True)
class HybridRetrievalResult:
    """Combined evidence chunks and graph relationships for grounded answer generation."""

    chunks: list[RetrievedChunk]
    graph_edges: list[GraphContextEdge]


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


def _extract_query_tokens(query: str) -> list[str]:
    return [tok for tok in _TOKEN_RE.findall(query) if len(tok) >= 2][:10]


def retrieve_hybrid_context(
    db: Session,
    repo_id: UUID,
    query: str,
    *,
    top_k: int | None = None,
    max_context_chunks: int | None = None,
    settings: Settings | None = None,
    embedder: EmbedderProtocol | None = None,
) -> HybridRetrievalResult:
    """Run semantic + keyword + graph-expanded retrieval scoped to `repo_id`."""
    active_settings = settings or get_settings()
    k = top_k or active_settings.rag_top_k
    max_chunks = max_context_chunks or active_settings.rag_max_context_chunks

    file_rows = db.execute(
        select(RepositoryFile.id, RepositoryFile.file_path).where(
            RepositoryFile.repository_id == repo_id
        )
    ).all()
    file_path_by_id = {fid: fpath for fid, fpath in file_rows}

    symbol_rows = db.scalars(
        select(CodeSymbol).where(CodeSymbol.repository_id == repo_id)
    ).all()
    symbol_by_id = {sym.id: sym for sym in symbol_rows}

    active_embedder = embedder or get_embedder(active_settings.jina_embedding_model)
    query_vector = active_embedder.embed_query(query)

    dialect_name = db.bind.dialect.name if db.bind is not None else "postgresql"
    candidate_limit = max(k * 2, 12)

    semantic_ranks: list[CodeChunk] = []
    keyword_ranks: list[CodeChunk] = []

    if dialect_name == "postgresql":
        semantic_ranks = list(
            db.scalars(
                select(CodeChunk)
                .where(
                    CodeChunk.repository_id == repo_id,
                    CodeChunk.embedding.is_not(None),
                )
                .order_by(CodeChunk.embedding.cosine_distance(query_vector))
                .limit(candidate_limit)
            ).all()
        )

        ts_query = func.plainto_tsquery("simple", query)
        keyword_ranks = list(
            db.scalars(
                select(CodeChunk)
                .where(
                    CodeChunk.repository_id == repo_id,
                    CodeChunk.search_vector.op("@@")(ts_query),
                )
                .order_by(func.ts_rank_cd(CodeChunk.search_vector, ts_query).desc())
                .limit(candidate_limit)
            ).all()
        )
    else:
        all_chunks = list(
            db.scalars(select(CodeChunk).where(CodeChunk.repository_id == repo_id)).all()
        )
        scored_sem = [
            (
                _cosine_similarity(query_vector, list(chunk.embedding)),
                chunk,
            )
            for chunk in all_chunks
            if chunk.embedding is not None
        ]
        scored_sem.sort(key=lambda item: item[0], reverse=True)
        semantic_ranks = [chunk for _, chunk in scored_sem[:candidate_limit]]

        tokens = [tok.lower() for tok in _extract_query_tokens(query)]
        scored_kw: list[tuple[int, CodeChunk]] = []
        for chunk in all_chunks:
            haystack = f"{file_path_by_id.get(chunk.file_id, '')} {chunk.content}".lower()
            hits = sum(haystack.count(tok) for tok in tokens)
            if hits > 0:
                scored_kw.append((hits, chunk))
        scored_kw.sort(key=lambda item: item[0], reverse=True)
        keyword_ranks = [chunk for _, chunk in scored_kw[:candidate_limit]]

    # Identifier-aware fallback if FTS returned few matches (e.g. partial camelCase or path tokens).
    if len(keyword_ranks) < 3:
        tokens = _extract_query_tokens(query)
        if tokens:
            seen_kw_ids = {c.id for c in keyword_ranks}
            token_clauses = [CodeChunk.content.ilike(f"%{tok}%") for tok in tokens[:5]]
            extra_kw = db.scalars(
                select(CodeChunk)
                .where(CodeChunk.repository_id == repo_id, or_(*token_clauses))
                .limit(candidate_limit)
            ).all()
            for item in extra_kw:
                if item.id not in seen_kw_ids:
                    keyword_ranks.append(item)
                    seen_kw_ids.add(item.id)

    # Reciprocal Rank Fusion (RRF)
    rrf_scores: dict[UUID, float] = defaultdict(float)
    chunk_by_id: dict[UUID, CodeChunk] = {}
    sources_by_id: dict[UUID, list[str]] = defaultdict(list)

    for rank, chunk in enumerate(semantic_ranks, start=1):
        chunk_by_id[chunk.id] = chunk
        rrf_scores[chunk.id] += 1.0 / (60 + rank)
        sources_by_id[chunk.id].append("semantic")

    for rank, chunk in enumerate(keyword_ranks, start=1):
        chunk_by_id[chunk.id] = chunk
        rrf_scores[chunk.id] += 1.0 / (60 + rank)
        sources_by_id[chunk.id].append("keyword")

    sorted_ids = sorted(rrf_scores.keys(), key=lambda cid: rrf_scores[cid], reverse=True)[:k]

    retrieved_chunks: list[RetrievedChunk] = []
    seed_symbol_ids: set[UUID] = set()

    for cid in sorted_ids:
        c = chunk_by_id[cid]
        sym = symbol_by_id.get(c.symbol_id) if c.symbol_id else None
        if sym is not None:
            seed_symbol_ids.add(sym.id)
        retrieved_chunks.append(
            RetrievedChunk(
                chunk_id=c.id,
                file_id=c.file_id,
                file_path=file_path_by_id.get(c.file_id, ""),
                symbol_id=c.symbol_id,
                symbol_qualified_name=sym.qualified_name if sym else None,
                chunk_type=c.chunk_type,
                start_line=c.start_line,
                end_line=c.end_line,
                content=c.content,
                score=round(rrf_scores[cid], 6),
                retrieval_sources=sources_by_id[cid],
            )
        )

    # Also seed graph lookup with symbols whose name matches a query token directly.
    query_tokens_lower = {tok.lower() for tok in _extract_query_tokens(query)}
    for sym in symbol_rows:
        if sym.name.lower() in query_tokens_lower and sym.symbol_type != "file":
            seed_symbol_ids.add(sym.id)

    graph_edges: list[GraphContextEdge] = []
    neighbor_symbol_ids: set[UUID] = set()

    if seed_symbol_ids:
        rels = db.scalars(
            select(CodeRelationship)
            .where(
                CodeRelationship.repository_id == repo_id,
                or_(
                    CodeRelationship.source_symbol_id.in_(seed_symbol_ids),
                    CodeRelationship.target_symbol_id.in_(seed_symbol_ids),
                ),
            )
            .order_by(CodeRelationship.confidence_level.desc())
            .limit(25)
        ).all()

        for rel in rels:
            src_sym = symbol_by_id.get(rel.source_symbol_id)
            tgt_sym = symbol_by_id.get(rel.target_symbol_id)
            if src_sym is None or tgt_sym is None:
                continue
            graph_edges.append(
                GraphContextEdge(
                    source_qualified_name=src_sym.qualified_name,
                    target_qualified_name=tgt_sym.qualified_name,
                    relationship_type=rel.relationship_type,
                    confidence_level=rel.confidence_level,
                    is_async=rel.is_async,
                    call_site_file_path=(
                        file_path_by_id.get(rel.call_site_file_id)
                        if rel.call_site_file_id
                        else None
                    ),
                    call_site_line=rel.call_site_line,
                )
            )
            if rel.source_symbol_id not in seed_symbol_ids:
                neighbor_symbol_ids.add(rel.source_symbol_id)
            if rel.target_symbol_id not in seed_symbol_ids:
                neighbor_symbol_ids.add(rel.target_symbol_id)

    # Graph expansion: pull neighbor chunks not already included up to max_chunks.
    if neighbor_symbol_ids and len(retrieved_chunks) < max_chunks:
        existing_chunk_ids = {item.chunk_id for item in retrieved_chunks}
        neighbor_chunks = db.scalars(
            select(CodeChunk)
            .where(
                CodeChunk.repository_id == repo_id,
                CodeChunk.symbol_id.in_(neighbor_symbol_ids),
            )
            .limit(max_chunks - len(retrieved_chunks))
        ).all()
        for nc in neighbor_chunks:
            if nc.id in existing_chunk_ids:
                continue
            sym = symbol_by_id.get(nc.symbol_id) if nc.symbol_id else None
            retrieved_chunks.append(
                RetrievedChunk(
                    chunk_id=nc.id,
                    file_id=nc.file_id,
                    file_path=file_path_by_id.get(nc.file_id, ""),
                    symbol_id=nc.symbol_id,
                    symbol_qualified_name=sym.qualified_name if sym else None,
                    chunk_type=nc.chunk_type,
                    start_line=nc.start_line,
                    end_line=nc.end_line,
                    content=nc.content,
                    score=0.005,
                    retrieval_sources=["graph_neighbor"],
                )
            )
            if len(retrieved_chunks) >= max_chunks:
                break

    return HybridRetrievalResult(chunks=retrieved_chunks, graph_edges=graph_edges)
