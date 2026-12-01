"""Read-only analyzer for repository contribution guidelines, setup docs, and entry points."""

from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models.code_graph import CodeSymbol
from app.models.repository import Repository, RepositoryFile
from app.modules.analysis.visualization_service import build_architecture_overview

_CONTRIBUTION_DOC_NAMES: frozenset[str] = frozenset(
    {
        "contributing.md",
        "contributing.rst",
        "contributing.txt",
        "readme.md",
        "readme.rst",
        "development.md",
        "hacking.md",
        "code_of_conduct.md",
        "pull_request_template.md",
        "architecture.md",
    }
)

_COMMAND_PREFIXES: tuple[str, ...] = (
    "pytest",
    "python -m pytest",
    "uvicorn",
    "npm ",
    "pnpm ",
    "yarn ",
    "ruff ",
    "flake8",
    "mypy",
    "cargo test",
    "go test",
    "docker compose",
    "alembic ",
)

_TEST_PATH_MARKERS: tuple[str, ...] = ("/tests/", "/test/", "/__tests__/")


@dataclass(frozen=True)
class GuidelineDocItem:
    """Detected contribution or onboarding document in the repository."""

    file_path: str
    doc_type: str
    title: str
    excerpt: str
    line_count: int


@dataclass(frozen=True)
class ModuleResponsibilityItem:
    """Summary of an architectural module's role and key files."""

    module_key: str
    role: str
    file_count: int
    symbol_count: int
    key_files: list[str]


@dataclass(frozen=True)
class StarterEntryPointItem:
    """Recommended code entry point for newcomers exploring the repository."""

    symbol_id: UUID
    name: str
    qualified_name: str
    symbol_type: str
    file_path: str
    start_line: int
    end_line: int
    signature: str | None


@dataclass(frozen=True)
class ContributionOverviewResult:
    """Complete read-only contribution and onboarding overview for a repository."""

    has_contributing_guide: bool
    guideline_docs: list[GuidelineDocItem]
    reference_commands: list[str]
    module_responsibilities: list[ModuleResponsibilityItem]
    starter_entry_points: list[StarterEntryPointItem]
    test_files: list[str]


def is_test_file(file_path: str) -> bool:
    """Identify whether a repository file path represents an automated test file."""
    lower = file_path.lower().replace("\\", "/")
    padded = f"/{lower}"
    name = PurePosixPath(lower).name

    if any(marker in padded for marker in _TEST_PATH_MARKERS):
        if name == "__init__.py" or name == "conftest.py":
            return False
        return True

    return (
        name.startswith("test_")
        or name.endswith("_test.py")
        or name.endswith("_test.go")
        or ".test." in name
        or ".spec." in name
    )


def _classify_doc_type(file_path: str) -> str | None:
    lower = file_path.lower().replace("\\", "/")
    name = PurePosixPath(lower).name
    if "contributing" in name:
        return "contributing_guide"
    if "pull_request_template" in lower or "issue_template" in lower:
        return "pr_or_issue_template"
    if name in {"development.md", "hacking.md"}:
        return "developer_guide"
    if name in {"readme.md", "readme.rst", "architecture.md"}:
        return "project_overview"
    if lower.startswith("docs/") and name.endswith(".md"):
        return "documentation"
    if name in _CONTRIBUTION_DOC_NAMES:
        return "documentation"
    return None


def _extract_heading_and_excerpt(content: str, fallback_name: str) -> tuple[str, str]:
    lines = [line.rstrip() for line in content.splitlines()]
    title = fallback_name
    excerpt_lines: list[str] = []

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("#") and title == fallback_name:
            title = stripped.lstrip("#").strip() or fallback_name
            continue
        if stripped and not stripped.startswith("```"):
            excerpt_lines.append(stripped)
        if len(" ".join(excerpt_lines)) >= 320:
            break

    excerpt = " ".join(excerpt_lines)[:320]
    if len(" ".join(excerpt_lines)) > 320:
        excerpt = f"{excerpt}..."
    return title, excerpt


def _extract_reference_commands(content: str) -> list[str]:
    """Extract read-only dev/test commands documented in fenced code blocks."""
    commands: list[str] = []
    in_code_block = False
    for raw_line in content.splitlines():
        stripped = raw_line.strip()
        if stripped.startswith("```"):
            in_code_block = not in_code_block
            continue
        if not in_code_block or not stripped or stripped.startswith("#"):
            continue
        cleaned = stripped.lstrip("$ ").strip()
        lower = cleaned.lower()
        if any(lower.startswith(prefix) for prefix in _COMMAND_PREFIXES):
            if cleaned not in commands and len(cleaned) <= 140:
                commands.append(cleaned)
        if len(commands) >= 12:
            break
    return commands


def build_contribution_overview(
    db: Session,
    repo: Repository,
    *,
    workspace_dir: Path | None = None,
    settings: Settings | None = None,
) -> ContributionOverviewResult:
    """Analyze contribution docs, module roles, tests, and starter entry points (read-only)."""
    active_settings = settings or get_settings()
    root_dir = (workspace_dir or (active_settings.repos_work_path / str(repo.id))).resolve()

    files = db.scalars(
        select(RepositoryFile)
        .where(RepositoryFile.repository_id == repo.id, RepositoryFile.is_ignored.is_(False))
        .order_by(RepositoryFile.file_path.asc())
    ).all()
    file_path_by_id = {f.id: f.file_path for f in files}

    guideline_docs: list[GuidelineDocItem] = []
    reference_commands: list[str] = []
    has_contributing_guide = False
    test_files: list[str] = []

    for f in files:
        if is_test_file(f.file_path):
            test_files.append(f.file_path)

        doc_type = _classify_doc_type(f.file_path)
        if doc_type is None:
            continue
        if doc_type == "contributing_guide":
            has_contributing_guide = True

        title = f.file_name
        excerpt = ""
        if root_dir.is_dir():
            candidate = root_dir / f.file_path
            if candidate.is_symlink():
                continue
            resolved = candidate.resolve()
            if resolved.is_relative_to(root_dir) and resolved.is_file():
                text = resolved.read_text(encoding="utf-8", errors="replace")[:16000]
                title, excerpt = _extract_heading_and_excerpt(text, f.file_name)
                for cmd in _extract_reference_commands(text):
                    if cmd not in reference_commands and len(reference_commands) < 12:
                        reference_commands.append(cmd)

        guideline_docs.append(
            GuidelineDocItem(
                file_path=f.file_path,
                doc_type=doc_type,
                title=title,
                excerpt=excerpt,
                line_count=f.line_count,
            )
        )

    doc_priority = {
        "contributing_guide": 0,
        "developer_guide": 1,
        "pr_or_issue_template": 2,
        "project_overview": 3,
        "documentation": 4,
    }
    guideline_docs.sort(key=lambda d: (doc_priority.get(d.doc_type, 9), d.file_path))

    arch = build_architecture_overview(db, repo.id)
    module_responsibilities = [
        ModuleResponsibilityItem(
            module_key=mod.module_key,
            role=mod.role,
            file_count=mod.file_count,
            symbol_count=mod.symbol_count,
            key_files=mod.file_paths[:5],
        )
        for mod in arch.modules
    ]

    symbols = db.scalars(
        select(CodeSymbol)
        .where(
            CodeSymbol.repository_id == repo.id,
            CodeSymbol.symbol_type.in_(("endpoint", "class", "function", "interface")),
        )
        .order_by(CodeSymbol.start_line.asc())
    ).all()

    by_priority: dict[str, list[CodeSymbol]] = defaultdict(list)
    for sym in symbols:
        fpath = file_path_by_id.get(sym.file_id, "")
        if not fpath or is_test_file(fpath):
            continue
        by_priority[sym.symbol_type].append(sym)

    starter_symbols: list[CodeSymbol] = []
    for sym_type in ("endpoint", "class", "function", "interface"):
        for sym in by_priority.get(sym_type, []):
            starter_symbols.append(sym)
            if len(starter_symbols) >= 8:
                break
        if len(starter_symbols) >= 8:
            break

    starter_entry_points = [
        StarterEntryPointItem(
            symbol_id=sym.id,
            name=sym.name,
            qualified_name=sym.qualified_name,
            symbol_type=sym.symbol_type,
            file_path=file_path_by_id.get(sym.file_id, ""),
            start_line=sym.start_line,
            end_line=sym.end_line,
            signature=sym.signature,
        )
        for sym in starter_symbols
    ]

    return ContributionOverviewResult(
        has_contributing_guide=has_contributing_guide,
        guideline_docs=guideline_docs,
        reference_commands=reference_commands,
        module_responsibilities=module_responsibilities,
        starter_entry_points=starter_entry_points,
        test_files=test_files,
    )
