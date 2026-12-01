"""Deterministic static code quality, hotspot, coupling, and dead-code analyzer."""

import re
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models.code_graph import CodeRelationship, CodeSymbol
from app.models.repository import Repository, RepositoryFile
from app.modules.contribution.guidelines_analyzer import is_test_file

_BRANCH_TOKEN_RE = re.compile(
    r"\b(if|elif|else|for|while|except|catch|case|switch)\b|&&|\|\||\?"
)
_CALLABLE_OR_TYPE_KINDS: frozenset[str] = frozenset(
    {"function", "method", "endpoint", "class"}
)
_CODE_FILE_LANGUAGES: frozenset[str] = frozenset(
    {"Python", "JavaScript", "JSX", "TypeScript", "TSX"}
)


@dataclass(frozen=True)
class ComplexityHotspotItem:
    """Ranked symbol exhibiting high line span, branching, or fan-out complexity."""

    symbol_id: UUID
    file_id: UUID
    file_path: str
    name: str
    qualified_name: str
    symbol_type: str
    start_line: int
    end_line: int
    line_span: int
    branch_count: int
    outgoing_calls: int
    incoming_callers: int
    complexity_score: float
    severity: str  # "high" | "medium" | "low"
    recommendation: str


@dataclass(frozen=True)
class CouplingSmellItem:
    """Detected circular import or high-coupling architectural smell."""

    smell_type: str  # "circular_import" | "high_fan_out" | "high_fan_in"
    severity: str  # "high" | "medium" | "low"
    confidence_level: str  # "statically_confirmed" | "inferred"
    title: str
    description: str
    involved_files: list[str]
    recommendation: str


@dataclass(frozen=True)
class DeadCodeCandidateItem:
    """Symbol with zero incoming graph references (inferred dead-code candidate)."""

    symbol_id: UUID
    file_path: str
    name: str
    qualified_name: str
    symbol_type: str
    start_line: int
    end_line: int
    line_span: int
    confidence_level: str
    caveat: str


@dataclass(frozen=True)
class QualityOverviewResult:
    """Complete read-only quality report for a repository."""

    quality_score: int
    grade: str
    analyzed_code_files: int
    total_symbols_evaluated: int
    docstring_coverage_pct: float
    circular_import_count: int
    high_complexity_count: int
    dead_code_candidate_count: int
    complexity_hotspots: list[ComplexityHotspotItem]
    coupling_smells: list[CouplingSmellItem]
    dead_code_candidates: list[DeadCodeCandidateItem]
    top_recommendations: list[str]


def _score_to_grade(score: int) -> str:
    if score >= 90:
        return "A"
    if score >= 80:
        return "B"
    if score >= 70:
        return "C"
    if score >= 55:
        return "D"
    return "F"


def _safe_read_file_lines(root_dir: Path, file_path: str) -> list[str] | None:
    if not root_dir.is_dir():
        return None
    candidate = root_dir / file_path
    if candidate.is_symlink():
        return None
    resolved = candidate.resolve()
    if not resolved.is_relative_to(root_dir) or not resolved.is_file():
        return None
    return resolved.read_text(encoding="utf-8", errors="replace").splitlines()


def _count_branches(lines: list[str] | None, start_line: int, end_line: int) -> int:
    if not lines:
        return 0
    slice_lines = lines[max(0, start_line - 1) : min(len(lines), end_line)]
    return sum(len(_BRANCH_TOKEN_RE.findall(line)) for line in slice_lines)


def _find_import_cycles(
    adj: dict[UUID, list[tuple[UUID, str]]],
    file_path_by_id: dict[UUID, str],
) -> list[tuple[list[str], str]]:
    """Find unique directed file-import cycles with worst-case edge confidence."""
    cycles: list[tuple[list[str], str]] = []
    seen_canonical: set[tuple[UUID, ...]] = set()
    max_cycles = 10

    def dfs(
        start_id: UUID,
        current_id: UUID,
        path: list[UUID],
        confidences: list[str],
        visited: set[UUID],
    ) -> None:
        if len(cycles) >= max_cycles or len(path) > 5:
            return
        for neighbor_id, conf in adj.get(current_id, []):
            if neighbor_id == start_id and len(path) >= 2:
                min_idx = min(range(len(path)), key=lambda i: str(path[i]))
                canonical = tuple(path[min_idx:] + path[:min_idx])
                if canonical not in seen_canonical:
                    seen_canonical.add(canonical)
                    cycle_paths = [file_path_by_id[fid] for fid in path] + [
                        file_path_by_id[start_id]
                    ]
                    edge_confs = confidences + [conf]
                    overall_conf = (
                        "statically_confirmed"
                        if all(c == "statically_confirmed" for c in edge_confs)
                        else "inferred"
                    )
                    cycles.append((cycle_paths, overall_conf))
                continue
            if neighbor_id not in visited and str(neighbor_id) > str(start_id):
                visited.add(neighbor_id)
                path.append(neighbor_id)
                confidences.append(conf)
                dfs(start_id, neighbor_id, path, confidences, visited)
                confidences.pop()
                path.pop()
                visited.remove(neighbor_id)

    for node_id in sorted(adj.keys(), key=str):
        if len(cycles) >= max_cycles:
            break
        dfs(node_id, node_id, [node_id], [], {node_id})

    return cycles


def analyze_repository_quality(
    db: Session,
    repo: Repository,
    *,
    workspace_dir: Path | None = None,
    settings: Settings | None = None,
) -> QualityOverviewResult:
    """Compute repository quality score, hotspots, coupling smells, and dead-code candidates."""
    active_settings = settings or get_settings()
    root_dir = (workspace_dir or (active_settings.repos_work_path / str(repo.id))).resolve()

    files = db.scalars(
        select(RepositoryFile)
        .where(RepositoryFile.repository_id == repo.id, RepositoryFile.is_ignored.is_(False))
        .order_by(RepositoryFile.file_path.asc())
    ).all()
    file_by_id = {f.id: f for f in files}
    code_files = [
        f
        for f in files
        if f.language in _CODE_FILE_LANGUAGES and not is_test_file(f.file_path)
    ]

    symbols = db.scalars(
        select(CodeSymbol).where(CodeSymbol.repository_id == repo.id)
    ).all()
    symbol_by_id = {s.id: s for s in symbols}

    relationships = db.scalars(
        select(CodeRelationship).where(CodeRelationship.repository_id == repo.id)
    ).all()

    incoming_by_sym: dict[UUID, int] = defaultdict(int)
    outgoing_by_sym: dict[UUID, int] = defaultdict(int)
    import_adj: dict[UUID, list[tuple[UUID, str]]] = defaultdict(list)
    import_in_degree: dict[UUID, int] = defaultdict(int)
    import_out_degree: dict[UUID, int] = defaultdict(int)
    file_call_out: dict[UUID, int] = defaultdict(int)

    for rel in relationships:
        incoming_by_sym[rel.target_symbol_id] += 1
        outgoing_by_sym[rel.source_symbol_id] += 1

        src_sym = symbol_by_id.get(rel.source_symbol_id)
        tgt_sym = symbol_by_id.get(rel.target_symbol_id)
        if src_sym is None or tgt_sym is None or src_sym.file_id == tgt_sym.file_id:
            continue

        if rel.relationship_type == "imports":
            import_adj[src_sym.file_id].append((tgt_sym.file_id, rel.confidence_level))
            import_out_degree[src_sym.file_id] += 1
            import_in_degree[tgt_sym.file_id] += 1
        elif rel.relationship_type == "calls":
            file_call_out[src_sym.file_id] += 1

    # Lazy file line cache so only relevant source files are read from disk.
    lines_cache: dict[str, list[str] | None] = {}

    def get_lines(path: str) -> list[str] | None:
        if path not in lines_cache:
            lines_cache[path] = _safe_read_file_lines(root_dir, path)
        return lines_cache[path]

    hotspots: list[ComplexityHotspotItem] = []
    dead_candidates: list[DeadCodeCandidateItem] = []
    documented_count = 0
    evaluated_symbols = 0

    for sym in symbols:
        f_obj = file_by_id.get(sym.file_id)
        if f_obj is None or is_test_file(f_obj.file_path):
            continue
        if sym.symbol_type not in _CALLABLE_OR_TYPE_KINDS:
            continue

        evaluated_symbols += 1
        if sym.docstring and sym.docstring.strip():
            documented_count += 1

        span = max(1, sym.end_line - sym.start_line + 1)
        out_calls = outgoing_by_sym.get(sym.id, 0)
        in_callers = incoming_by_sym.get(sym.id, 0)
        branches = _count_branches(get_lines(f_obj.file_path), sym.start_line, sym.end_line)

        complexity_score = round(span * 0.65 + branches * 2.2 + out_calls * 1.8, 2)
        if span >= 60 or branches >= 12 or out_calls >= 8 or complexity_score >= 55:
            severity = "high"
        elif span >= 25 or branches >= 5 or out_calls >= 4 or complexity_score >= 24:
            severity = "medium"
        else:
            severity = "low"

        if span >= 8 or branches >= 3 or out_calls >= 3:
            if sym.symbol_type == "class":
                rec = f"Split cohesive responsibilities in class {sym.name} into smaller helpers."
            elif out_calls >= 6:
                rec = f"Reduce fan-out dependencies in {sym.name} ({out_calls} outgoing edges)."
            elif branches >= 6:
                rec = (
                    f"Flatten branching ({branches} control tokens) in {sym.name} "
                    "via early returns or helper extraction."
                )
            else:
                rec = f"Decompose {sym.name} ({span} lines) into single-purpose functions."

            hotspots.append(
                ComplexityHotspotItem(
                    symbol_id=sym.id,
                    file_id=sym.file_id,
                    file_path=f_obj.file_path,
                    name=sym.name,
                    qualified_name=sym.qualified_name,
                    symbol_type=sym.symbol_type,
                    start_line=sym.start_line,
                    end_line=sym.end_line,
                    line_span=span,
                    branch_count=branches,
                    outgoing_calls=out_calls,
                    incoming_callers=in_callers,
                    complexity_score=complexity_score,
                    severity=severity,
                    recommendation=rec,
                )
            )

        # Unreferenced non-entry symbols are surfaced as inferred dead-code hints.
        lower_name = sym.name.lower()
        is_entry_or_magic = (
            sym.symbol_type == "endpoint"
            or sym.name.startswith("__")
            or lower_name in {"main", "setup", "teardown", "handler"}
        )
        if in_callers == 0 and not is_entry_or_magic and sym.symbol_type in {"function", "class"}:
            dead_candidates.append(
                DeadCodeCandidateItem(
                    symbol_id=sym.id,
                    file_path=f_obj.file_path,
                    name=sym.name,
                    qualified_name=sym.qualified_name,
                    symbol_type=sym.symbol_type,
                    start_line=sym.start_line,
                    end_line=sym.end_line,
                    line_span=span,
                    confidence_level="inferred",
                    caveat=(
                        "Zero static incoming references found; verify dynamic calls, callbacks, "
                        "or CLI decorators before removing."
                    ),
                )
            )

    hotspots.sort(key=lambda item: (-item.complexity_score, -item.line_span, item.file_path))
    dead_candidates.sort(key=lambda item: (-item.line_span, item.file_path, item.start_line))

    # Coupling & circular dependency detection
    file_path_by_id = {f.id: f.file_path for f in files}
    cycles = _find_import_cycles(import_adj, file_path_by_id)
    coupling_smells: list[CouplingSmellItem] = []

    for cycle_paths, conf in cycles:
        coupling_smells.append(
            CouplingSmellItem(
                smell_type="circular_import",
                severity="high",
                confidence_level=conf,
                title=f"Circular import cycle ({len(cycle_paths) - 1} modules)",
                description=" -> ".join(cycle_paths),
                involved_files=list(dict.fromkeys(cycle_paths)),
                recommendation=(
                    "Extract shared types/interfaces into a neutral module so imports flow "
                    "in one direction."
                ),
            )
        )

    for f_obj in code_files:
        out_imports = import_out_degree.get(f_obj.id, 0)
        out_calls = file_call_out.get(f_obj.id, 0)
        in_imports = import_in_degree.get(f_obj.id, 0)

        if out_imports >= 4 or out_calls >= 10:
            coupling_smells.append(
                CouplingSmellItem(
                    smell_type="high_fan_out",
                    severity="high" if out_imports >= 7 or out_calls >= 16 else "medium",
                    confidence_level="statically_confirmed",
                    title=f"High fan-out hub: {f_obj.file_name}",
                    description=(
                        f"{f_obj.file_path} depends on {out_imports} internal module(s) with "
                        f"{out_calls} outbound cross-file call(s)."
                    ),
                    involved_files=[f_obj.file_path],
                    recommendation=(
                        "Split orchestration from domain logic and inject narrow abstractions."
                    ),
                )
            )
        elif in_imports >= 5:
            coupling_smells.append(
                CouplingSmellItem(
                    smell_type="high_fan_in",
                    severity="low",
                    confidence_level="statically_confirmed",
                    title=f"High fan-in core dependency: {f_obj.file_name}",
                    description=(
                        f"{in_imports} modules depend on {f_obj.file_path}; breaking signature "
                        "changes here will cascade widely."
                    ),
                    involved_files=[f_obj.file_path],
                    recommendation=(
                        "Keep public interfaces backwards-compatible and add regression tests."
                    ),
                )
            )

    doc_cov = (
        round((documented_count / evaluated_symbols) * 100.0, 1)
        if evaluated_symbols > 0
        else 100.0
    )
    high_complexity_count = sum(1 for h in hotspots if h.severity == "high")
    med_complexity_count = sum(1 for h in hotspots if h.severity == "medium")

    # Compute bounded 0..100 score.
    score = 100
    score -= min(24, len(cycles) * 12)
    score -= min(25, high_complexity_count * 7 + med_complexity_count * 2)
    high_fan_out_count = sum(1 for s in coupling_smells if s.smell_type == "high_fan_out")
    score -= min(18, high_fan_out_count * 6)
    if evaluated_symbols > 0:
        dead_ratio = len(dead_candidates) / evaluated_symbols
        score -= min(12, round(dead_ratio * 25))
    if doc_cov < 60.0 and evaluated_symbols > 0:
        score -= min(10, round((60.0 - doc_cov) * 0.2))
    score = max(25, min(100, int(score)))

    top_recs: list[str] = []
    if cycles:
        top_recs.append(
            f"Resolve {len(cycles)} circular import cycle(s) starting with "
            f"{cycles[0][0][0]} <-> {cycles[0][0][1]}."
        )
    if hotspots:
        h0 = hotspots[0]
        top_recs.append(
            f"Refactor top complexity hotspot {h0.name} in {h0.file_path} "
            f"({h0.line_span} lines, {h0.branch_count} branches)."
        )
    if dead_candidates:
        top_recs.append(
            f"Audit {len(dead_candidates)} unreferenced symbol candidate(s) "
            f"(starting with {dead_candidates[0].name} in {dead_candidates[0].file_path})."
        )
    if evaluated_symbols > 0 and doc_cov < 50.0:
        top_recs.append(
            f"Improve symbol docstring coverage (currently {doc_cov:.1f}% across "
            f"{evaluated_symbols} evaluated code symbols)."
        )
    if not top_recs:
        top_recs.append(
            "Codebase structure looks clean: low branching, minimal coupling, and zero cycles."
        )

    return QualityOverviewResult(
        quality_score=score,
        grade=_score_to_grade(score),
        analyzed_code_files=len(code_files),
        total_symbols_evaluated=evaluated_symbols,
        docstring_coverage_pct=doc_cov,
        circular_import_count=len(cycles),
        high_complexity_count=high_complexity_count,
        dead_code_candidate_count=len(dead_candidates),
        complexity_hotspots=hotspots[:20],
        coupling_smells=coupling_smells[:15],
        dead_code_candidates=dead_candidates[:20],
        top_recommendations=top_recs[:6],
    )
