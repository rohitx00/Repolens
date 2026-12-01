"""Backend query and graph-shaping services for Phase 4 codebase visualizations."""

from collections import Counter, defaultdict, deque
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.code_graph import CodeRelationship, CodeSymbol
from app.models.repository import RepositoryFile

_FLOW_EDGE_TYPES: frozenset[str] = frozenset({"calls", "awaits"})


@dataclass
class TreeSymbolItem:
    """Symbol node nested inside a file in the repository explorer tree."""

    id: UUID
    name: str
    qualified_name: str
    symbol_type: str
    start_line: int
    end_line: int
    signature: str | None
    is_async: bool
    children: list["TreeSymbolItem"] = field(default_factory=list)


@dataclass
class TreeNodeItem:
    """Folder or file node in the hierarchical repository explorer tree."""

    node_type: str  # "folder" | "file"
    name: str
    path: str
    file_id: UUID | None = None
    language: str | None = None
    line_count: int | None = None
    children: list["TreeNodeItem"] = field(default_factory=list)
    symbols: list[TreeSymbolItem] = field(default_factory=list)


@dataclass(frozen=True)
class ArchitectureModuleItem:
    """Aggregated architectural module representing a directory/package boundary."""

    module_key: str
    label: str
    role: str
    file_count: int
    symbol_count: int
    languages: dict[str, int]
    file_paths: list[str]
    incoming_edge_count: int
    outgoing_edge_count: int


@dataclass(frozen=True)
class ArchitectureEdgeItem:
    """Aggregated dependency edge between two architectural modules."""

    source_module: str
    target_module: str
    edge_count: int
    relationship_types: list[str]
    confirmed_count: int
    inferred_count: int


@dataclass(frozen=True)
class ArchitectureOverviewResult:
    """Module-level architecture graph payload."""

    modules: list[ArchitectureModuleItem]
    edges: list[ArchitectureEdgeItem]


@dataclass(frozen=True)
class ExecutionFlowNodeItem:
    """Symbol participating in a selected execution-flow subgraph."""

    symbol: CodeSymbol
    file_path: str
    depth: int
    is_root: bool
    is_shared_callee: bool
    incoming_count_in_flow: int
    outgoing_count_in_flow: int


@dataclass(frozen=True)
class ExecutionFlowEdgeItem:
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


@dataclass(frozen=True)
class ExecutionFlowStepItem:
    """Single animated step in the execution-flow playback sequence."""

    step_index: int
    direction: str  # "request" | "response"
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


@dataclass(frozen=True)
class ExecutionFlowResult:
    """Complete execution-flow graph and step-by-step sequence."""

    root_symbol: CodeSymbol
    root_file_path: str
    nodes: list[ExecutionFlowNodeItem]
    edges: list[ExecutionFlowEdgeItem]
    steps: list[ExecutionFlowStepItem]
    incoming_callers: list[ExecutionFlowEdgeItem]


def _infer_module_role(module_key: str) -> str:
    lower = module_key.lower()
    if any(token in lower for token in ("api", "route", "controller", "endpoint")):
        return "API / Routes"
    if any(token in lower for token in ("model", "schema", "entity", "migration", "alembic")):
        return "Data & Schemas"
    if any(token in lower for token in ("service", "module", "engine", "analysis", "ingestion")):
        return "Domain Services"
    if any(token in lower for token in ("component", "page", "view", "ui", "hook", "store")):
        return "UI & Views"
    if any(token in lower for token in ("core", "config", "util", "lib", "shared", "common")):
        return "Core / Utilities"
    if any(token in lower for token in ("test", "spec")):
        return "Tests"
    return "Module"


def _module_key_for_path(file_path: str) -> str:
    parts = PurePosixPath(file_path).parts
    if len(parts) <= 1:
        return "(root)"
    if len(parts) == 2:
        return parts[0]
    return f"{parts[0]}/{parts[1]}"


def build_repository_tree(db: Session, repo_id: UUID) -> list[TreeNodeItem]:
    """Construct a sorted hierarchical folder/file/symbol tree for a repository."""
    files = db.scalars(
        select(RepositoryFile)
        .where(RepositoryFile.repository_id == repo_id, RepositoryFile.is_ignored.is_(False))
        .order_by(RepositoryFile.file_path.asc())
    ).all()

    symbols = db.scalars(
        select(CodeSymbol)
        .where(CodeSymbol.repository_id == repo_id, CodeSymbol.symbol_type != "file")
        .order_by(CodeSymbol.start_line.asc(), CodeSymbol.name.asc())
    ).all()

    symbols_by_file: dict[UUID, list[CodeSymbol]] = defaultdict(list)
    for sym in symbols:
        symbols_by_file[sym.file_id].append(sym)

    def build_symbol_hierarchy(file_syms: list[CodeSymbol]) -> list[TreeSymbolItem]:
        item_map: dict[UUID, TreeSymbolItem] = {}
        roots: list[TreeSymbolItem] = []
        for sym in file_syms:
            meta = sym.metadata_json or {}
            item_map[sym.id] = TreeSymbolItem(
                id=sym.id,
                name=sym.name,
                qualified_name=sym.qualified_name,
                symbol_type=sym.symbol_type,
                start_line=sym.start_line,
                end_line=sym.end_line,
                signature=sym.signature,
                is_async=bool(meta.get("is_async", False)),
            )
        for sym in file_syms:
            node = item_map[sym.id]
            if sym.parent_symbol_id and sym.parent_symbol_id in item_map:
                item_map[sym.parent_symbol_id].children.append(node)
            else:
                roots.append(node)
        return roots

    root_children: dict[str, TreeNodeItem] = {}
    folder_registry: dict[str, TreeNodeItem] = {}

    def ensure_folder(folder_path: str) -> TreeNodeItem:
        if folder_path in folder_registry:
            return folder_registry[folder_path]
        posix = PurePosixPath(folder_path)
        node = TreeNodeItem(node_type="folder", name=posix.name, path=folder_path)
        folder_registry[folder_path] = node
        if len(posix.parts) == 1:
            root_children[folder_path] = node
        else:
            parent_node = ensure_folder(posix.parent.as_posix())
            parent_node.children.append(node)
        return node

    for repo_file in files:
        posix = PurePosixPath(repo_file.file_path)
        file_node = TreeNodeItem(
            node_type="file",
            name=repo_file.file_name,
            path=repo_file.file_path,
            file_id=repo_file.id,
            language=repo_file.language,
            line_count=repo_file.line_count,
            symbols=build_symbol_hierarchy(symbols_by_file.get(repo_file.id, [])),
        )
        if len(posix.parts) == 1:
            root_children[repo_file.file_path] = file_node
        else:
            parent_folder = ensure_folder(posix.parent.as_posix())
            parent_folder.children.append(file_node)

    def sort_tree(nodes: list[TreeNodeItem]) -> list[TreeNodeItem]:
        nodes.sort(key=lambda item: (0 if item.node_type == "folder" else 1, item.name.lower()))
        for item in nodes:
            if item.children:
                sort_tree(item.children)
        return nodes

    return sort_tree(list(root_children.values()))


def build_architecture_overview(db: Session, repo_id: UUID) -> ArchitectureOverviewResult:
    """Aggregate repository files, symbols, and relationships into architectural modules."""
    files = db.scalars(
        select(RepositoryFile)
        .where(RepositoryFile.repository_id == repo_id, RepositoryFile.is_ignored.is_(False))
        .order_by(RepositoryFile.file_path.asc())
    ).all()
    file_path_by_id = {f.id: f.file_path for f in files}

    symbols = db.scalars(
        select(CodeSymbol).where(CodeSymbol.repository_id == repo_id)
    ).all()
    symbol_module_by_id: dict[UUID, str] = {}
    module_symbol_counts: Counter[str] = Counter()

    for sym in symbols:
        path = file_path_by_id.get(sym.file_id)
        if not path:
            continue
        mod_key = _module_key_for_path(path)
        symbol_module_by_id[sym.id] = mod_key
        if sym.symbol_type != "file":
            module_symbol_counts[mod_key] += 1

    module_files: dict[str, list[str]] = defaultdict(list)
    module_languages: dict[str, Counter[str]] = defaultdict(Counter)
    for f in files:
        mod_key = _module_key_for_path(f.file_path)
        module_files[mod_key].append(f.file_path)
        if f.language:
            module_languages[mod_key][f.language] += 1

    relationships = db.scalars(
        select(CodeRelationship).where(CodeRelationship.repository_id == repo_id)
    ).all()

    edge_agg: dict[tuple[str, str], dict] = {}
    incoming_counts: Counter[str] = Counter()
    outgoing_counts: Counter[str] = Counter()

    for rel in relationships:
        src_mod = symbol_module_by_id.get(rel.source_symbol_id)
        tgt_mod = symbol_module_by_id.get(rel.target_symbol_id)
        if not src_mod or not tgt_mod or src_mod == tgt_mod:
            continue
        pair = (src_mod, tgt_mod)
        bucket = edge_agg.setdefault(
            pair,
            {
                "edge_count": 0,
                "types": set(),
                "confirmed": 0,
                "inferred": 0,
            },
        )
        bucket["edge_count"] += 1
        bucket["types"].add(rel.relationship_type)
        if rel.confidence_level == "statically_confirmed":
            bucket["confirmed"] += 1
        else:
            bucket["inferred"] += 1
        outgoing_counts[src_mod] += 1
        incoming_counts[tgt_mod] += 1

    modules = [
        ArchitectureModuleItem(
            module_key=mod_key,
            label=mod_key,
            role=_infer_module_role(mod_key),
            file_count=len(paths),
            symbol_count=module_symbol_counts[mod_key],
            languages=dict(module_languages[mod_key]),
            file_paths=paths,
            incoming_edge_count=incoming_counts[mod_key],
            outgoing_edge_count=outgoing_counts[mod_key],
        )
        for mod_key, paths in sorted(module_files.items())
    ]

    edges = [
        ArchitectureEdgeItem(
            source_module=src,
            target_module=tgt,
            edge_count=data["edge_count"],
            relationship_types=sorted(data["types"]),
            confirmed_count=data["confirmed"],
            inferred_count=data["inferred"],
        )
        for (src, tgt), data in sorted(edge_agg.items())
    ]

    return ArchitectureOverviewResult(modules=modules, edges=edges)


def build_execution_flow(
    db: Session,
    repo_id: UUID,
    root_symbol_id: UUID,
    *,
    max_depth: int = 5,
) -> ExecutionFlowResult:
    """Build a reachable execution-flow graph and step-by-step request/response trace."""
    files = db.execute(
        select(RepositoryFile.id, RepositoryFile.file_path).where(
            RepositoryFile.repository_id == repo_id
        )
    ).all()
    file_path_by_id = {fid: fpath for fid, fpath in files}

    symbols = db.scalars(
        select(CodeSymbol).where(CodeSymbol.repository_id == repo_id)
    ).all()
    symbols_by_id = {sym.id: sym for sym in symbols}

    root_symbol = symbols_by_id.get(root_symbol_id)
    if root_symbol is None:
        raise LookupError(f"Symbol '{root_symbol_id}' not found in repository.")

    relationships = db.scalars(
        select(CodeRelationship)
        .where(
            CodeRelationship.repository_id == repo_id,
            CodeRelationship.relationship_type.in_(_FLOW_EDGE_TYPES),
        )
        .order_by(CodeRelationship.call_site_line.asc())
    ).all()

    outgoing_by_src: dict[UUID, list[CodeRelationship]] = defaultdict(list)
    incoming_to_root: list[ExecutionFlowEdgeItem] = []

    for rel in relationships:
        outgoing_by_src[rel.source_symbol_id].append(rel)
        if rel.target_symbol_id == root_symbol_id:
            incoming_to_root.append(
                ExecutionFlowEdgeItem(
                    id=rel.id,
                    source_symbol_id=rel.source_symbol_id,
                    target_symbol_id=rel.target_symbol_id,
                    relationship_type=rel.relationship_type,
                    confidence_level=rel.confidence_level,
                    is_async=rel.is_async,
                    supports_return_flow=not rel.is_async,
                    call_site_file_path=(
                        file_path_by_id.get(rel.call_site_file_id)
                        if rel.call_site_file_id
                        else None
                    ),
                    call_site_line=rel.call_site_line,
                )
            )

    # BFS to discover reachable execution subgraph without assuming a strict tree.
    depth_by_node: dict[UUID, int] = {root_symbol_id: 0}
    queue: deque[tuple[UUID, int]] = deque([(root_symbol_id, 0)])
    subgraph_edges: list[ExecutionFlowEdgeItem] = []
    seen_edge_ids: set[UUID] = set()
    in_flow_counts: Counter[UUID] = Counter()
    out_flow_counts: Counter[UUID] = Counter()

    while queue:
        current_id, depth = queue.popleft()
        if depth >= max_depth:
            continue
        for rel in outgoing_by_src.get(current_id, []):
            target_id = rel.target_symbol_id
            if target_id not in symbols_by_id:
                continue
            if rel.id not in seen_edge_ids:
                seen_edge_ids.add(rel.id)
                subgraph_edges.append(
                    ExecutionFlowEdgeItem(
                        id=rel.id,
                        source_symbol_id=rel.source_symbol_id,
                        target_symbol_id=rel.target_symbol_id,
                        relationship_type=rel.relationship_type,
                        confidence_level=rel.confidence_level,
                        is_async=rel.is_async,
                        supports_return_flow=not rel.is_async,
                        call_site_file_path=(
                            file_path_by_id.get(rel.call_site_file_id)
                            if rel.call_site_file_id
                            else None
                        ),
                        call_site_line=rel.call_site_line,
                    )
                )
                in_flow_counts[target_id] += 1
                out_flow_counts[current_id] += 1

            if target_id not in depth_by_node:
                depth_by_node[target_id] = depth + 1
                queue.append((target_id, depth + 1))

    nodes = [
        ExecutionFlowNodeItem(
            symbol=symbols_by_id[sym_id],
            file_path=file_path_by_id.get(symbols_by_id[sym_id].file_id, ""),
            depth=depth,
            is_root=(sym_id == root_symbol_id),
            is_shared_callee=(in_flow_counts[sym_id] > 1),
            incoming_count_in_flow=in_flow_counts[sym_id],
            outgoing_count_in_flow=out_flow_counts[sym_id],
        )
        for sym_id, depth in sorted(
            depth_by_node.items(),
            key=lambda pair: (pair[1], symbols_by_id[pair[0]].start_line),
        )
    ]

    # Build deterministic DFS call/return playback steps with cycle prevention.
    edges_by_source: dict[UUID, list[ExecutionFlowEdgeItem]] = defaultdict(list)
    for edge in subgraph_edges:
        edges_by_source[edge.source_symbol_id].append(edge)

    steps: list[ExecutionFlowStepItem] = []
    max_steps = 500

    def walk_steps(current_id: UUID, depth: int, ancestors: set[UUID]) -> None:
        if depth >= max_depth or len(steps) >= max_steps:
            return
        for edge in edges_by_source.get(current_id, []):
            if len(steps) >= max_steps:
                return
            target_id = edge.target_symbol_id
            src_sym = symbols_by_id.get(current_id)
            tgt_sym = symbols_by_id.get(target_id)
            if src_sym is None or tgt_sym is None:
                continue

            req_verb = "Await" if edge.is_async else "Call"
            steps.append(
                ExecutionFlowStepItem(
                    step_index=len(steps) + 1,
                    direction="request",
                    edge_id=edge.id,
                    source_symbol_id=current_id,
                    target_symbol_id=target_id,
                    active_symbol_id=target_id,
                    source_name=src_sym.name,
                    target_name=tgt_sym.name,
                    relationship_type=edge.relationship_type,
                    confidence_level=edge.confidence_level,
                    is_async=edge.is_async,
                    supports_return_flow=edge.supports_return_flow,
                    file_path=edge.call_site_file_path or file_path_by_id.get(src_sym.file_id),
                    line_number=edge.call_site_line or tgt_sym.start_line,
                    label=f"{req_verb} {tgt_sym.name}()",
                )
            )

            if target_id not in ancestors:
                ancestors.add(target_id)
                walk_steps(target_id, depth + 1, ancestors)
                ancestors.remove(target_id)

            if edge.supports_return_flow and len(steps) < max_steps:
                steps.append(
                    ExecutionFlowStepItem(
                        step_index=len(steps) + 1,
                        direction="response",
                        edge_id=edge.id,
                        source_symbol_id=target_id,
                        target_symbol_id=current_id,
                        active_symbol_id=current_id,
                        source_name=tgt_sym.name,
                        target_name=src_sym.name,
                        relationship_type="returns_to",
                        confidence_level=edge.confidence_level,
                        is_async=False,
                        supports_return_flow=True,
                        file_path=file_path_by_id.get(src_sym.file_id),
                        line_number=edge.call_site_line or src_sym.start_line,
                        label=f"Return from {tgt_sym.name}() to {src_sym.name}()",
                    )
                )

    walk_steps(root_symbol_id, 0, {root_symbol_id})

    return ExecutionFlowResult(
        root_symbol=root_symbol,
        root_file_path=file_path_by_id.get(root_symbol.file_id, ""),
        nodes=nodes,
        edges=subgraph_edges,
        steps=steps,
        incoming_callers=incoming_to_root,
    )
