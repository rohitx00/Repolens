"""Shared data structures and helpers for language-specific Tree-sitter extractors."""

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class ExtractedSymbol:
    """Normalized structural code entity extracted from a source file AST."""

    symbol_type: str
    name: str
    qualified_name: str
    parent_qualified_name: str | None
    start_line: int
    end_line: int
    signature: str | None = None
    docstring: str | None = None
    is_exported: bool = False
    is_async: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ExtractedImport:
    """Normalized import/dependency statement extracted from a source file."""

    source_qualified_name: str
    module_specifier: str
    imported_names: list[tuple[str, str]]
    line_number: int
    is_relative: bool = False
    relative_level: int = 0


@dataclass(frozen=True)
class ExtractedCall:
    """Normalized static call expression extracted from a source file."""

    caller_qualified_name: str
    callee_name: str
    callee_qualifier: str | None
    full_expression: str
    line_number: int
    is_async: bool = False


@dataclass(frozen=True)
class ExtractedInheritance:
    """Normalized class inheritance or interface implementation reference."""

    child_qualified_name: str
    base_name: str
    relationship_type: str
    line_number: int


@dataclass
class FileParseResult:
    """Complete static analysis output for a single repository source file."""

    file_path: str
    language: str
    symbols: list[ExtractedSymbol] = field(default_factory=list)
    imports: list[ExtractedImport] = field(default_factory=list)
    calls: list[ExtractedCall] = field(default_factory=list)
    inheritances: list[ExtractedInheritance] = field(default_factory=list)


def node_text(source_bytes: bytes, node: Any) -> str:
    """Decode the exact UTF-8 source slice covered by a Tree-sitter node."""
    return source_bytes[node.start_byte : node.end_byte].decode("utf-8", errors="replace")


def clean_signature(raw_header: str, max_len: int = 300) -> str:
    """Normalize whitespace in a declaration header for display."""
    collapsed = " ".join(raw_header.split())
    if len(collapsed) > max_len:
        return f"{collapsed[: max_len - 3]}..."
    return collapsed
