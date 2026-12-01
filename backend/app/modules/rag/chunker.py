"""Code-aware and documentation-aware file chunker preserving exact line numbers."""

from dataclasses import dataclass
from uuid import UUID

from app.models.code_graph import CodeSymbol

_DOC_LANGUAGES: frozenset[str] = frozenset({"Markdown", "reStructuredText", "Text"})
_CONFIG_LANGUAGES: frozenset[str] = frozenset(
    {"JSON", "YAML", "TOML", "XML", "INI", "Config", "Dotenv", "Dockerfile", "Makefile"}
)
_SYMBOL_CHUNK_TYPES: frozenset[str] = frozenset(
    {"endpoint", "function", "method", "interface", "class"}
)

MAX_CHUNK_LINES = 80
WINDOW_LINES = 60
WINDOW_OVERLAP = 15
MAX_CHUNK_CHARS = 2000
CHAR_SLICE_OVERLAP = 200


@dataclass(frozen=True)
class PreparedChunk:
    """Line-accurate chunk ready for embedding and full-text indexing."""

    file_id: UUID
    file_path: str
    symbol_id: UUID | None
    symbol_qualified_name: str | None
    chunk_index: int
    chunk_type: str
    start_line: int
    end_line: int
    content: str
    token_count: int
    embedding_text: str
    search_text: str


def _classify_chunk_type(language: str | None) -> str:
    if language in _DOC_LANGUAGES:
        return "documentation"
    if language in _CONFIG_LANGUAGES:
        return "config"
    return "code"


def _estimate_tokens(text: str) -> int:
    return max(1, len(text.split()))


def _split_line_range(
    lines: list[str],
    start_line: int,
    end_line: int,
    *,
    max_lines: int = MAX_CHUNK_LINES,
    window_lines: int = WINDOW_LINES,
    overlap: int = WINDOW_OVERLAP,
) -> list[tuple[int, int]]:
    total = end_line - start_line + 1
    if total <= max_lines:
        return [(start_line, end_line)]

    windows: list[tuple[int, int]] = []
    stride = max(1, window_lines - overlap)
    cursor = start_line
    while cursor <= end_line:
        win_end = min(end_line, cursor + window_lines - 1)
        windows.append((cursor, win_end))
        if win_end == end_line:
            break
        cursor += stride
    return windows


def chunk_repository_file(
    *,
    file_id: UUID,
    file_path: str,
    language: str | None,
    source_text: str,
    symbols: list[CodeSymbol],
    starting_index: int = 0,
) -> list[PreparedChunk]:
    """Chunk a repository file along AST symbol boundaries and sliding line windows."""
    if not source_text.strip():
        return []

    lines = source_text.splitlines()
    total_lines = len(lines)
    if total_lines == 0:
        return []

    base_chunk_type = _classify_chunk_type(language)
    chunks: list[PreparedChunk] = []
    covered_lines: set[int] = set()
    next_idx = starting_index

    def emit_piece(
        start_l: int,
        end_l: int,
        snippet: str,
        *,
        sym: CodeSymbol | None,
        c_type: str,
    ) -> None:
        nonlocal next_idx
        if not snippet.strip():
            return
        sym_qname = sym.qualified_name if sym is not None else None
        header = f"File: {file_path} (L{start_l}-L{end_l})"
        if sym_qname:
            header += f" | Symbol: {sym_qname}"
        if sym and sym.signature:
            header += f" | Signature: {sym.signature}"
        embedding_text = f"{header}\n{snippet}"
        search_text = f"{file_path} {sym_qname or ''} {snippet}"

        chunks.append(
            PreparedChunk(
                file_id=file_id,
                file_path=file_path,
                symbol_id=sym.id if sym else None,
                symbol_qualified_name=sym_qname,
                chunk_index=next_idx,
                chunk_type=c_type,
                start_line=start_l,
                end_line=end_l,
                content=snippet,
                token_count=_estimate_tokens(snippet),
                embedding_text=embedding_text,
                search_text=search_text,
            )
        )
        next_idx += 1

    def append_chunk(
        start_l: int,
        end_l: int,
        *,
        sym: CodeSymbol | None,
        c_type: str,
    ) -> None:
        slice_lines = lines[start_l - 1 : end_l]
        snippet = "\n".join(slice_lines)
        if not snippet.strip():
            return
        if len(snippet) <= MAX_CHUNK_CHARS:
            emit_piece(start_l, end_l, snippet, sym=sym, c_type=c_type)
            return

        # Sub-split oversized blocks by line budget, and slice ultra-long single lines.
        buf: list[str] = []
        buf_chars = 0
        buf_start = start_l

        for offset, line_text in enumerate(slice_lines):
            cur_line = start_l + offset
            if len(line_text) > MAX_CHUNK_CHARS:
                if buf:
                    emit_piece(buf_start, cur_line - 1, "\n".join(buf), sym=sym, c_type=c_type)
                    buf = []
                    buf_chars = 0
                stride = max(1, MAX_CHUNK_CHARS - CHAR_SLICE_OVERLAP)
                for pos in range(0, len(line_text), stride):
                    piece = line_text[pos : pos + MAX_CHUNK_CHARS]
                    emit_piece(cur_line, cur_line, piece, sym=sym, c_type=c_type)
                    if pos + MAX_CHUNK_CHARS >= len(line_text):
                        break
                buf_start = cur_line + 1
                continue

            added_len = len(line_text) + (1 if buf else 0)
            if buf and buf_chars + added_len > MAX_CHUNK_CHARS:
                emit_piece(buf_start, cur_line - 1, "\n".join(buf), sym=sym, c_type=c_type)
                buf = [line_text]
                buf_chars = len(line_text)
                buf_start = cur_line
            else:
                buf.append(line_text)
                buf_chars += added_len

        if buf:
            emit_piece(buf_start, end_l, "\n".join(buf), sym=sym, c_type=c_type)

    # Prefer granular AST symbols (functions, methods, endpoints, interfaces, small classes).
    eligible_symbols = sorted(
        [s for s in symbols if s.symbol_type in _SYMBOL_CHUNK_TYPES],
        key=lambda s: (s.start_line, s.end_line),
    )
    has_children = {s.parent_symbol_id for s in eligible_symbols if s.parent_symbol_id is not None}

    for sym in eligible_symbols:
        s_start = max(1, sym.start_line)
        s_end = min(total_lines, sym.end_line)
        if s_start > s_end:
            continue
        # If a class has nested methods, let its methods become chunks while keeping class header.
        if sym.symbol_type == "class" and sym.id in has_children and (s_end - s_start + 1) > 30:
            child_starts = [
                c.start_line
                for c in eligible_symbols
                if c.parent_symbol_id == sym.id and c.start_line > s_start
            ]
            header_end = min(s_end, (min(child_starts) - 1) if child_starts else s_start + 15)
            if header_end >= s_start:
                append_chunk(s_start, header_end, sym=sym, c_type="code")
                covered_lines.update(range(s_start, header_end + 1))
            continue

        for w_start, w_end in _split_line_range(lines, s_start, s_end):
            append_chunk(w_start, w_end, sym=sym, c_type="code")
            covered_lines.update(range(w_start, w_end + 1))

    # Chunk contiguous uncovered ranges (imports, module globals, docs, config files).
    uncovered_ranges: list[tuple[int, int]] = []
    range_start: int | None = None
    for line_no in range(1, total_lines + 1):
        if line_no not in covered_lines:
            if range_start is None:
                range_start = line_no
        else:
            if range_start is not None:
                uncovered_ranges.append((range_start, line_no - 1))
                range_start = None
    if range_start is not None:
        uncovered_ranges.append((range_start, total_lines))

    for u_start, u_end in uncovered_ranges:
        for w_start, w_end in _split_line_range(lines, u_start, u_end):
            append_chunk(w_start, w_end, sym=None, c_type=base_chunk_type)

    return chunks
