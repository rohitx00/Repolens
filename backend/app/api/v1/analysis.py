"""API v1 endpoints for Phase 3 static code analysis and code knowledge graph."""

from collections import Counter
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.code_graph import CodeRelationship, CodeSymbol
from app.models.repository import Repository, RepositoryFile
from app.modules.analysis.service import (
    AnalysisBusyError,
    AnalysisWorkspaceMissingError,
    schedule_static_analysis,
)
from app.modules.analysis.visualization_service import (
    TreeNodeItem,
    TreeSymbolItem,
    build_architecture_overview,
    build_execution_flow,
    build_repository_tree,
)
from app.schemas.analysis import (
    ArchitectureEdgeResponse,
    ArchitectureModuleResponse,
    ArchitectureOverviewResponse,
    CodeKnowledgeGraphResponse,
    CodeRelationshipResponse,
    CodeSymbolResponse,
    ExecutionFlowEdgeResponse,
    ExecutionFlowNodeResponse,
    ExecutionFlowResponse,
    ExecutionFlowStepResponse,
    GraphStatsResponse,
    RepositoryTreeNodeResponse,
    RepositoryTreeResponse,
    SymbolDetailResponse,
    SymbolListResponse,
    TreeSymbolResponse,
)
from app.schemas.repository import RepositorySummaryResponse

router = APIRouter(prefix="/repositories", tags=["Static Analysis"])
DbSession = Annotated[Session, Depends(get_db)]


def _get_repo_or_404(db: Session, repo_id: UUID) -> Repository:
    repo = db.get(Repository, repo_id)
    if repo is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Repository '{repo_id}' not found.",
        )
    return repo


def _file_path_map(db: Session, repo_id: UUID) -> dict[UUID, str]:
    rows = db.execute(
        select(RepositoryFile.id, RepositoryFile.file_path).where(
            RepositoryFile.repository_id == repo_id
        )
    ).all()
    return {file_id: file_path for file_id, file_path in rows}


def _serialize_symbol(sym: CodeSymbol, file_paths: dict[UUID, str]) -> CodeSymbolResponse:
    return CodeSymbolResponse(
        id=sym.id,
        file_id=sym.file_id,
        file_path=file_paths.get(sym.file_id, ""),
        parent_symbol_id=sym.parent_symbol_id,
        symbol_type=sym.symbol_type,
        name=sym.name,
        qualified_name=sym.qualified_name,
        start_line=sym.start_line,
        end_line=sym.end_line,
        signature=sym.signature,
        docstring=sym.docstring,
        is_exported=sym.is_exported,
        metadata_json=sym.metadata_json,
    )


def _serialize_relationship(
    rel: CodeRelationship,
    symbols_by_id: dict[UUID, CodeSymbol],
    file_paths: dict[UUID, str],
) -> CodeRelationshipResponse:
    src = symbols_by_id.get(rel.source_symbol_id)
    tgt = symbols_by_id.get(rel.target_symbol_id)
    return CodeRelationshipResponse(
        id=rel.id,
        source_symbol_id=rel.source_symbol_id,
        target_symbol_id=rel.target_symbol_id,
        source_qualified_name=src.qualified_name if src else "",
        target_qualified_name=tgt.qualified_name if tgt else "",
        source_name=src.name if src else "",
        target_name=tgt.name if tgt else "",
        relationship_type=rel.relationship_type,
        confidence_level=rel.confidence_level,
        is_async=rel.is_async,
        call_site_file_path=(
            file_paths.get(rel.call_site_file_id) if rel.call_site_file_id else None
        ),
        call_site_line=rel.call_site_line,
        metadata_json=rel.metadata_json,
    )


@router.post(
    "/{repo_id}/analyze",
    response_model=RepositorySummaryResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Run Tree-sitter static code analysis on an ingested repository",
)
def trigger_static_analysis(
    repo_id: UUID,
    background_tasks: BackgroundTasks,
    db: DbSession,
) -> RepositorySummaryResponse:
    """Parse supported source files via Tree-sitter and build the code knowledge graph."""
    repo = _get_repo_or_404(db, repo_id)
    try:
        updated = schedule_static_analysis(db, repo, background_tasks)
    except AnalysisBusyError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except AnalysisWorkspaceMissingError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    return RepositorySummaryResponse.model_validate(updated)


@router.get(
    "/{repo_id}/symbols",
    response_model=SymbolListResponse,
    summary="List extracted code symbols for a repository",
)
def list_repository_symbols(
    repo_id: UUID,
    db: DbSession,
    file_path: str | None = Query(default=None),
    symbol_type: str | None = Query(default=None),
    search: str | None = Query(default=None),
) -> SymbolListResponse:
    """Return extracted code symbols with optional file, type, and name filters."""
    _get_repo_or_404(db, repo_id)
    file_paths = _file_path_map(db, repo_id)

    all_symbols = db.scalars(
        select(CodeSymbol)
        .where(CodeSymbol.repository_id == repo_id)
        .order_by(CodeSymbol.file_id.asc(), CodeSymbol.start_line.asc())
    ).all()

    counts_by_type = dict(Counter(sym.symbol_type for sym in all_symbols))

    filtered: list[CodeSymbolResponse] = []
    search_lower = search.strip().lower() if search else None
    for sym in all_symbols:
        sym_file_path = file_paths.get(sym.file_id, "")
        if file_path and sym_file_path != file_path:
            continue
        if symbol_type and sym.symbol_type != symbol_type:
            continue
        if search_lower and (
            search_lower not in sym.name.lower()
            and search_lower not in sym.qualified_name.lower()
        ):
            continue
        filtered.append(_serialize_symbol(sym, file_paths))

    filtered.sort(key=lambda item: (item.file_path, item.start_line, item.name))
    return SymbolListResponse(
        items=filtered,
        total=len(filtered),
        counts_by_type=counts_by_type,
    )


@router.get(
    "/{repo_id}/symbols/{symbol_id}",
    response_model=SymbolDetailResponse,
    summary="Get symbol details with incoming and outgoing graph relationships",
)
def get_symbol_detail(
    repo_id: UUID,
    symbol_id: UUID,
    db: DbSession,
) -> SymbolDetailResponse:
    """Return a symbol and its statically confirmed or inferred callers and callees."""
    _get_repo_or_404(db, repo_id)
    sym = db.scalar(
        select(CodeSymbol).where(
            CodeSymbol.repository_id == repo_id,
            CodeSymbol.id == symbol_id,
        )
    )
    if sym is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Symbol '{symbol_id}' not found.",
        )

    file_paths = _file_path_map(db, repo_id)
    all_symbols = db.scalars(
        select(CodeSymbol).where(CodeSymbol.repository_id == repo_id)
    ).all()
    symbols_by_id = {item.id: item for item in all_symbols}

    incoming_rows = db.scalars(
        select(CodeRelationship).where(
            CodeRelationship.repository_id == repo_id,
            CodeRelationship.target_symbol_id == symbol_id,
        )
    ).all()
    outgoing_rows = db.scalars(
        select(CodeRelationship).where(
            CodeRelationship.repository_id == repo_id,
            CodeRelationship.source_symbol_id == symbol_id,
        )
    ).all()

    return SymbolDetailResponse(
        symbol=_serialize_symbol(sym, file_paths),
        incoming_relationships=[
            _serialize_relationship(rel, symbols_by_id, file_paths) for rel in incoming_rows
        ],
        outgoing_relationships=[
            _serialize_relationship(rel, symbols_by_id, file_paths) for rel in outgoing_rows
        ],
    )


@router.get(
    "/{repo_id}/graph",
    response_model=CodeKnowledgeGraphResponse,
    summary="Retrieve the initial code knowledge graph for a repository",
)
def get_repository_graph(
    repo_id: UUID,
    db: DbSession,
    relationship_type: str | None = Query(default=None),
    confidence_level: str | None = Query(default=None),
) -> CodeKnowledgeGraphResponse:
    """Return symbol nodes, directed relationship edges, and graph summary counts."""
    repo = _get_repo_or_404(db, repo_id)
    file_paths = _file_path_map(db, repo_id)

    symbols = db.scalars(
        select(CodeSymbol)
        .where(CodeSymbol.repository_id == repo_id)
        .order_by(CodeSymbol.start_line.asc())
    ).all()
    symbols_by_id = {sym.id: sym for sym in symbols}

    rel_stmt = select(CodeRelationship).where(CodeRelationship.repository_id == repo_id)
    if relationship_type:
        rel_stmt = rel_stmt.where(CodeRelationship.relationship_type == relationship_type)
    if confidence_level:
        rel_stmt = rel_stmt.where(CodeRelationship.confidence_level == confidence_level)

    relationships = db.scalars(rel_stmt).all()

    nodes = [_serialize_symbol(sym, file_paths) for sym in symbols]
    edges = [_serialize_relationship(rel, symbols_by_id, file_paths) for rel in relationships]

    stats = GraphStatsResponse(
        total_symbols=len(nodes),
        total_relationships=len(edges),
        symbols_by_type=dict(Counter(node.symbol_type for node in nodes)),
        relationships_by_type=dict(Counter(edge.relationship_type for edge in edges)),
        relationships_by_confidence=dict(Counter(edge.confidence_level for edge in edges)),
    )

    return CodeKnowledgeGraphResponse(
        repository_id=repo.id,
        analyzed_commit_sha=repo.analyzed_commit_sha,
        nodes=nodes,
        edges=edges,
        stats=stats,
    )


def _serialize_tree_symbol(item: TreeSymbolItem) -> TreeSymbolResponse:
    return TreeSymbolResponse(
        id=item.id,
        name=item.name,
        qualified_name=item.qualified_name,
        symbol_type=item.symbol_type,
        start_line=item.start_line,
        end_line=item.end_line,
        signature=item.signature,
        is_async=item.is_async,
        children=[_serialize_tree_symbol(child) for child in item.children],
    )


def _serialize_tree_node(item: TreeNodeItem) -> RepositoryTreeNodeResponse:
    return RepositoryTreeNodeResponse(
        node_type=item.node_type,
        name=item.name,
        path=item.path,
        file_id=item.file_id,
        language=item.language,
        line_count=item.line_count,
        children=[_serialize_tree_node(child) for child in item.children],
        symbols=[_serialize_tree_symbol(sym) for sym in item.symbols],
    )


@router.get(
    "/{repo_id}/tree",
    response_model=RepositoryTreeResponse,
    summary="Retrieve hierarchical repository folder, file, and symbol tree",
)
def get_repository_tree(repo_id: UUID, db: DbSession) -> RepositoryTreeResponse:
    """Return nested folder/file/symbol tree for the interactive Code Explorer."""
    repo = _get_repo_or_404(db, repo_id)
    items = build_repository_tree(db, repo.id)
    return RepositoryTreeResponse(
        repository_id=repo.id,
        items=[_serialize_tree_node(item) for item in items],
    )


@router.get(
    "/{repo_id}/architecture",
    response_model=ArchitectureOverviewResponse,
    summary="Retrieve aggregated module-level architecture graph",
)
def get_repository_architecture(repo_id: UUID, db: DbSession) -> ArchitectureOverviewResponse:
    """Return directory/package modules and aggregated cross-module dependencies."""
    repo = _get_repo_or_404(db, repo_id)
    overview = build_architecture_overview(db, repo.id)
    return ArchitectureOverviewResponse(
        repository_id=repo.id,
        modules=[
            ArchitectureModuleResponse(
                module_key=mod.module_key,
                label=mod.label,
                role=mod.role,
                file_count=mod.file_count,
                symbol_count=mod.symbol_count,
                languages=mod.languages,
                file_paths=mod.file_paths,
                incoming_edge_count=mod.incoming_edge_count,
                outgoing_edge_count=mod.outgoing_edge_count,
            )
            for mod in overview.modules
        ],
        edges=[
            ArchitectureEdgeResponse(
                source_module=edge.source_module,
                target_module=edge.target_module,
                edge_count=edge.edge_count,
                relationship_types=edge.relationship_types,
                confirmed_count=edge.confirmed_count,
                inferred_count=edge.inferred_count,
            )
            for edge in overview.edges
        ],
    )


@router.get(
    "/{repo_id}/execution-flow",
    response_model=ExecutionFlowResponse,
    summary="Trace execution flow and supported return steps for a symbol",
)
def get_symbol_execution_flow(
    repo_id: UUID,
    db: DbSession,
    symbol_id: Annotated[UUID, Query()],
    max_depth: Annotated[int, Query(ge=1, le=10)] = 5,
) -> ExecutionFlowResponse:
    """Build reachable call graph and request/response steps from a selected symbol."""
    repo = _get_repo_or_404(db, repo_id)
    file_paths = _file_path_map(db, repo.id)
    try:
        flow = build_execution_flow(db, repo.id, symbol_id, max_depth=max_depth)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    return ExecutionFlowResponse(
        repository_id=repo.id,
        root_symbol=_serialize_symbol(flow.root_symbol, file_paths),
        nodes=[
            ExecutionFlowNodeResponse(
                symbol=_serialize_symbol(node.symbol, file_paths),
                depth=node.depth,
                is_root=node.is_root,
                is_shared_callee=node.is_shared_callee,
                incoming_count_in_flow=node.incoming_count_in_flow,
                outgoing_count_in_flow=node.outgoing_count_in_flow,
            )
            for node in flow.nodes
        ],
        edges=[
            ExecutionFlowEdgeResponse(
                id=edge.id,
                source_symbol_id=edge.source_symbol_id,
                target_symbol_id=edge.target_symbol_id,
                relationship_type=edge.relationship_type,
                confidence_level=edge.confidence_level,
                is_async=edge.is_async,
                supports_return_flow=edge.supports_return_flow,
                call_site_file_path=edge.call_site_file_path,
                call_site_line=edge.call_site_line,
            )
            for edge in flow.edges
        ],
        steps=[
            ExecutionFlowStepResponse(
                step_index=step.step_index,
                direction=step.direction,
                edge_id=step.edge_id,
                source_symbol_id=step.source_symbol_id,
                target_symbol_id=step.target_symbol_id,
                active_symbol_id=step.active_symbol_id,
                source_name=step.source_name,
                target_name=step.target_name,
                relationship_type=step.relationship_type,
                confidence_level=step.confidence_level,
                is_async=step.is_async,
                supports_return_flow=step.supports_return_flow,
                file_path=step.file_path,
                line_number=step.line_number,
                label=step.label,
            )
            for step in flow.steps
        ],
        incoming_callers=[
            ExecutionFlowEdgeResponse(
                id=edge.id,
                source_symbol_id=edge.source_symbol_id,
                target_symbol_id=edge.target_symbol_id,
                relationship_type=edge.relationship_type,
                confidence_level=edge.confidence_level,
                is_async=edge.is_async,
                supports_return_flow=edge.supports_return_flow,
                call_site_file_path=edge.call_site_file_path,
                call_site_line=edge.call_site_line,
            )
            for edge in flow.incoming_callers
        ],
    )
