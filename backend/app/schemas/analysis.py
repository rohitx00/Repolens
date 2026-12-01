"""Pydantic schemas for Phase 3 static code analysis symbols and knowledge graph."""

from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class CodeSymbolResponse(BaseModel):
    """Represents an extracted code symbol with file path and line boundaries."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    file_id: UUID
    file_path: str
    parent_symbol_id: UUID | None
    symbol_type: str
    name: str
    qualified_name: str
    start_line: int
    end_line: int
    signature: str | None
    docstring: str | None
    is_exported: bool
    metadata_json: dict[str, Any] | None


class SymbolListResponse(BaseModel):
    """Paginated/filtered symbol listing with type breakdown."""

    items: list[CodeSymbolResponse]
    total: int
    counts_by_type: dict[str, int]


class CodeRelationshipResponse(BaseModel):
    """Directed edge in the code knowledge graph with confidence and async metadata."""

    id: UUID
    source_symbol_id: UUID
    target_symbol_id: UUID
    source_qualified_name: str
    target_qualified_name: str
    source_name: str
    target_name: str
    relationship_type: str
    confidence_level: str
    is_async: bool
    call_site_file_path: str | None
    call_site_line: int | None
    metadata_json: dict[str, Any] | None


class SymbolDetailResponse(BaseModel):
    """Detailed symbol metadata with incoming and outgoing code relationships."""

    symbol: CodeSymbolResponse
    incoming_relationships: list[CodeRelationshipResponse]
    outgoing_relationships: list[CodeRelationshipResponse]


class GraphStatsResponse(BaseModel):
    """Summary counts for the repository code knowledge graph."""

    total_symbols: int
    total_relationships: int
    symbols_by_type: dict[str, int]
    relationships_by_type: dict[str, int]
    relationships_by_confidence: dict[str, int]


class CodeKnowledgeGraphResponse(BaseModel):
    """Initial code knowledge graph payload for a repository."""

    repository_id: UUID
    analyzed_commit_sha: str | None
    nodes: list[CodeSymbolResponse]
    edges: list[CodeRelationshipResponse]
    stats: GraphStatsResponse


class TreeSymbolResponse(BaseModel):
    """Nested symbol item displayed under a file in the Code Explorer tree."""

    id: UUID
    name: str
    qualified_name: str
    symbol_type: str
    start_line: int
    end_line: int
    signature: str | None
    is_async: bool
    children: list["TreeSymbolResponse"]


class RepositoryTreeNodeResponse(BaseModel):
    """Folder or file item in the hierarchical repository explorer."""

    node_type: str
    name: str
    path: str
    file_id: UUID | None = None
    language: str | None = None
    line_count: int | None = None
    children: list["RepositoryTreeNodeResponse"]
    symbols: list[TreeSymbolResponse]


class RepositoryTreeResponse(BaseModel):
    """Full hierarchical tree payload for a repository."""

    repository_id: UUID
    items: list[RepositoryTreeNodeResponse]


class ArchitectureModuleResponse(BaseModel):
    """Aggregated architectural module node."""

    module_key: str
    label: str
    role: str
    file_count: int
    symbol_count: int
    languages: dict[str, int]
    file_paths: list[str]
    incoming_edge_count: int
    outgoing_edge_count: int


class ArchitectureEdgeResponse(BaseModel):
    """Aggregated dependency edge between two architectural modules."""

    source_module: str
    target_module: str
    edge_count: int
    relationship_types: list[str]
    confirmed_count: int
    inferred_count: int


class ArchitectureOverviewResponse(BaseModel):
    """Module-level architecture graph response."""

    repository_id: UUID
    modules: list[ArchitectureModuleResponse]
    edges: list[ArchitectureEdgeResponse]


class ExecutionFlowNodeResponse(BaseModel):
    """Node participating in a selected execution-flow subgraph."""

    symbol: CodeSymbolResponse
    depth: int
    is_root: bool
    is_shared_callee: bool
    incoming_count_in_flow: int
    outgoing_count_in_flow: int


class ExecutionFlowEdgeResponse(BaseModel):
    """Directed edge in an execution-flow subgraph."""

    id: UUID
    source_symbol_id: UUID
    target_symbol_id: UUID
    relationship_type: str
    confidence_level: str
    is_async: bool
    supports_return_flow: bool
    call_site_file_path: str | None
    call_site_line: int | None


class ExecutionFlowStepResponse(BaseModel):
    """Single step in the request/response execution-flow animation sequence."""

    step_index: int
    direction: str
    edge_id: UUID
    source_symbol_id: UUID
    target_symbol_id: UUID
    active_symbol_id: UUID
    source_name: str
    target_name: str
    relationship_type: str
    confidence_level: str
    is_async: bool
    supports_return_flow: bool
    file_path: str | None
    line_number: int | None
    label: str


class ExecutionFlowResponse(BaseModel):
    """Reachable execution-flow graph and step-by-step trace for a selected symbol."""

    repository_id: UUID
    root_symbol: CodeSymbolResponse
    nodes: list[ExecutionFlowNodeResponse]
    edges: list[ExecutionFlowEdgeResponse]
    steps: list[ExecutionFlowStepResponse]
    incoming_callers: list[ExecutionFlowEdgeResponse]
