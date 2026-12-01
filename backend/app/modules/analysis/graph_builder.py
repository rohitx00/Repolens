"""Code knowledge graph builder resolving AST symbols, imports, and calls."""

from collections import defaultdict
from dataclasses import dataclass
from pathlib import PurePosixPath
from uuid import UUID, uuid4

from app.models.code_graph import CodeRelationship, CodeSymbol
from app.modules.analysis.extractor_base import ExtractedSymbol, FileParseResult

_IGNORED_BUILTIN_NAMES: frozenset[str] = frozenset(
    {
        "print",
        "len",
        "str",
        "int",
        "float",
        "bool",
        "list",
        "dict",
        "set",
        "tuple",
        "range",
        "enumerate",
        "zip",
        "map",
        "filter",
        "sorted",
        "reversed",
        "any",
        "all",
        "min",
        "max",
        "sum",
        "abs",
        "round",
        "isinstance",
        "issubclass",
        "hasattr",
        "getattr",
        "setattr",
        "super",
        "type",
        "object",
        "open",
        "next",
        "iter",
        "repr",
        "format",
        "append",
        "extend",
        "insert",
        "pop",
        "remove",
        "clear",
        "copy",
        "keys",
        "values",
        "items",
        "get",
        "update",
        "strip",
        "lstrip",
        "rstrip",
        "split",
        "join",
        "replace",
        "lower",
        "upper",
        "startswith",
        "endswith",
        "encode",
        "decode",
        "log",
        "info",
        "warn",
        "warning",
        "error",
        "debug",
        "exception",
        "push",
        "shift",
        "unshift",
        "slice",
        "splice",
        "forEach",
        "reduce",
        "find",
        "some",
        "every",
        "includes",
        "indexOf",
        "trim",
        "toString",
        "valueOf",
        "parse",
        "stringify",
        "resolve",
        "reject",
        "then",
        "catch",
        "finally",
        "setTimeout",
        "clearTimeout",
        "setInterval",
        "clearInterval",
        "fetch",
        "useState",
        "useEffect",
        "useCallback",
        "useMemo",
        "useRef",
    }
)

_JS_EXT_CANDIDATES: tuple[str, ...] = (
    "",
    ".ts",
    ".tsx",
    ".js",
    ".jsx",
    ".mjs",
    ".cjs",
    "/index.ts",
    "/index.tsx",
    "/index.js",
    "/index.jsx",
)


@dataclass(frozen=True)
class GraphBuildResult:
    """ORM entities ready to be persisted for a repository's code knowledge graph."""

    symbols: list[CodeSymbol]
    relationships: list[CodeRelationship]


def _build_python_module_index(file_paths: set[str]) -> dict[str, str]:
    """Map dotted Python module names (including stripped src/app roots) to repo file paths."""
    index: dict[str, str] = {}
    for path_str in sorted(file_paths):
        if not path_str.endswith((".py", ".pyi")):
            continue
        p = PurePosixPath(path_str)
        parts = list(p.parts)
        if parts[-1] in {"__init__.py", "__init__.pyi"}:
            mod_parts = parts[:-1]
        else:
            mod_parts = parts[:-1] + [p.stem]

        if mod_parts:
            full_mod = ".".join(mod_parts)
            index.setdefault(full_mod, path_str)
            # Also index relative to common source roots (e.g. backend/, src/).
            for prefix in ("src", "backend", "app", "lib"):
                if len(mod_parts) > 1 and mod_parts[0] == prefix:
                    index.setdefault(".".join(mod_parts[1:]), path_str)
    return index


def _resolve_python_import(
    current_file: str,
    module_specifier: str,
    is_relative: bool,
    relative_level: int,
    py_module_index: dict[str, str],
    file_paths: set[str],
) -> str | None:
    if is_relative:
        cur_parts = list(PurePosixPath(current_file).parent.parts)
        up_levels = max(0, relative_level - 1)
        if up_levels > len(cur_parts):
            return None
        base_parts = cur_parts[: len(cur_parts) - up_levels] if up_levels else cur_parts
        mod_parts = [part for part in module_specifier.split(".") if part]
        candidate_parts = base_parts + mod_parts
        if not candidate_parts:
            return None
        base_path = "/".join(candidate_parts)
        for suffix in (".py", "/__init__.py"):
            candidate = f"{base_path}{suffix}"
            if candidate in file_paths:
                return candidate
        return None

    if module_specifier in py_module_index:
        return py_module_index[module_specifier]
    return None


def _resolve_js_import(
    current_file: str,
    module_specifier: str,
    file_paths: set[str],
) -> str | None:
    if module_specifier.startswith("."):
        base_dir = PurePosixPath(current_file).parent
        joined = (base_dir / module_specifier).as_posix()
        parts: list[str] = []
        for seg in joined.split("/"):
            if seg in {"", "."}:
                continue
            if seg == "..":
                if not parts:
                    return None
                parts.pop()
            else:
                parts.append(seg)
        normalized = "/".join(parts)
        for ext in _JS_EXT_CANDIDATES:
            candidate = f"{normalized}{ext}"
            if candidate in file_paths:
                return candidate
        return None

    if module_specifier.startswith("@/"):
        stripped = module_specifier[2:]
        for root_prefix in ("src", "frontend/src", ""):
            base = f"{root_prefix}/{stripped}".strip("/")
            for ext in _JS_EXT_CANDIDATES:
                candidate = f"{base}{ext}"
                if candidate in file_paths:
                    return candidate
    return None


def build_code_knowledge_graph(
    repository_id: UUID,
    parse_results: list[FileParseResult],
    file_id_by_path: dict[str, UUID],
) -> GraphBuildResult:
    """Resolve parsed AST symbols, imports, inheritance, and calls into graph rows."""
    symbol_rows: list[CodeSymbol] = []
    symbol_id_by_qname: dict[str, UUID] = {}
    extracted_by_qname: dict[str, ExtractedSymbol] = {}

    file_paths = {res.file_path for res in parse_results if res.file_path in file_id_by_path}
    file_symbol_ids: dict[str, UUID] = {}
    file_local_symbols: dict[str, dict[str, UUID]] = defaultdict(dict)
    class_methods: dict[str, dict[str, UUID]] = defaultdict(dict)
    repo_callables_by_name: dict[str, list[UUID]] = defaultdict(list)
    repo_classes_by_name: dict[str, list[UUID]] = defaultdict(list)

    # Pass 1: Assign UUIDs and create CodeSymbol ORM objects.
    for res in parse_results:
        file_id = file_id_by_path.get(res.file_path)
        if file_id is None:
            continue

        for sym in res.symbols:
            if sym.qualified_name in symbol_id_by_qname:
                continue
            sym_id = uuid4()
            symbol_id_by_qname[sym.qualified_name] = sym_id
            extracted_by_qname[sym.qualified_name] = sym

            if sym.symbol_type == "file":
                file_symbol_ids[res.file_path] = sym_id
            else:
                file_local_symbols[res.file_path].setdefault(sym.name, sym_id)

            if sym.symbol_type in {"function", "method", "endpoint"}:
                repo_callables_by_name[sym.name].append(sym_id)
            if sym.symbol_type in {"class", "interface"}:
                repo_classes_by_name[sym.name].append(sym_id)
            if sym.symbol_type == "method" and sym.parent_qualified_name:
                class_methods[sym.parent_qualified_name][sym.name] = sym_id

    for res in parse_results:
        file_id = file_id_by_path.get(res.file_path)
        if file_id is None:
            continue

        seen_in_file: set[str] = set()
        for sym in res.symbols:
            if sym.qualified_name in seen_in_file:
                continue
            seen_in_file.add(sym.qualified_name)
            sym_id = symbol_id_by_qname[sym.qualified_name]
            parent_id = (
                symbol_id_by_qname.get(sym.parent_qualified_name)
                if sym.parent_qualified_name
                else None
            )
            symbol_rows.append(
                CodeSymbol(
                    id=sym_id,
                    repository_id=repository_id,
                    file_id=file_id,
                    parent_symbol_id=parent_id,
                    symbol_type=sym.symbol_type,
                    name=sym.name,
                    qualified_name=sym.qualified_name,
                    start_line=sym.start_line,
                    end_line=sym.end_line,
                    signature=sym.signature,
                    docstring=sym.docstring,
                    is_exported=sym.is_exported,
                    metadata_json=sym.metadata or None,
                )
            )

    py_module_index = _build_python_module_index(file_paths)

    file_imported_symbols: dict[str, dict[str, UUID]] = defaultdict(dict)
    file_imported_modules: dict[str, dict[str, str]] = defaultdict(dict)

    relationship_rows: list[CodeRelationship] = []
    dedup_edges: set[tuple[UUID, UUID, str, int | None]] = set()

    def add_edge(
        source_id: UUID | None,
        target_id: UUID | None,
        rel_type: str,
        confidence: str,
        *,
        is_async: bool = False,
        call_site_file_id: UUID | None = None,
        call_site_line: int | None = None,
        metadata: dict | None = None,
    ) -> None:
        if source_id is None or target_id is None or source_id == target_id:
            return
        dedup_key = (source_id, target_id, rel_type, call_site_line)
        if dedup_key in dedup_edges:
            return
        dedup_edges.add(dedup_key)
        relationship_rows.append(
            CodeRelationship(
                repository_id=repository_id,
                source_symbol_id=source_id,
                target_symbol_id=target_id,
                relationship_type=rel_type,
                confidence_level=confidence,
                is_async=is_async,
                call_site_file_id=call_site_file_id,
                call_site_line=call_site_line,
                metadata_json=metadata,
            )
        )

    # Pass 2: Resolve imports across repository files.
    for res in parse_results:
        source_file_id = file_id_by_path.get(res.file_path)
        source_file_sym_id = file_symbol_ids.get(res.file_path)
        if source_file_id is None or source_file_sym_id is None:
            continue

        for imp in res.imports:
            target_path: str | None = None
            if res.language == "Python":
                target_path = _resolve_python_import(
                    res.file_path,
                    imp.module_specifier,
                    imp.is_relative,
                    imp.relative_level,
                    py_module_index,
                    file_paths,
                )
                # Handle `from pkg import submodule` where pkg/__init__.py + pkg/submodule.py exists
                if target_path is None and imp.module_specifier:
                    for orig_name, local_alias in imp.imported_names:
                        if orig_name == "*":
                            continue
                        sub_mod = f"{imp.module_specifier}.{orig_name}"
                        sub_target = _resolve_python_import(
                            res.file_path,
                            sub_mod,
                            imp.is_relative,
                            imp.relative_level,
                            py_module_index,
                            file_paths,
                        )
                        if sub_target is not None:
                            add_edge(
                                source_file_sym_id,
                                file_symbol_ids.get(sub_target),
                                "imports",
                                "statically_confirmed",
                                call_site_file_id=source_file_id,
                                call_site_line=imp.line_number,
                                metadata={"module": sub_mod},
                            )
                            file_imported_modules[res.file_path][local_alias] = sub_target
            else:
                target_path = _resolve_js_import(res.file_path, imp.module_specifier, file_paths)

            if target_path is None:
                continue

            target_file_sym_id = file_symbol_ids.get(target_path)
            add_edge(
                source_file_sym_id,
                target_file_sym_id,
                "imports",
                "statically_confirmed",
                call_site_file_id=source_file_id,
                call_site_line=imp.line_number,
                metadata={"module": imp.module_specifier},
            )

            target_locals = file_local_symbols.get(target_path, {})
            for orig_name, local_alias in imp.imported_names:
                if orig_name == "*":
                    file_imported_modules[res.file_path][local_alias] = target_path
                    continue
                if orig_name in target_locals:
                    file_imported_symbols[res.file_path][local_alias] = target_locals[orig_name]
                elif orig_name == "default" and len(target_locals) == 1:
                    only_sym_id = next(iter(target_locals.values()))
                    file_imported_symbols[res.file_path][local_alias] = only_sym_id

    # Pass 3: Resolve inheritance, interface implementation, and static/inferred calls.
    for res in parse_results:
        source_file_id = file_id_by_path.get(res.file_path)
        if source_file_id is None:
            continue
        local_syms = file_local_symbols.get(res.file_path, {})
        imported_syms = file_imported_symbols.get(res.file_path, {})
        imported_mods = file_imported_modules.get(res.file_path, {})

        for inh in res.inheritances:
            child_id = symbol_id_by_qname.get(inh.child_qualified_name)
            if child_id is None:
                continue
            target_id: UUID | None = None
            confidence = "statically_confirmed"
            if inh.base_name in local_syms:
                target_id = local_syms[inh.base_name]
            elif inh.base_name in imported_syms:
                target_id = imported_syms[inh.base_name]
            elif len(repo_classes_by_name.get(inh.base_name, [])) == 1:
                target_id = repo_classes_by_name[inh.base_name][0]
                confidence = "inferred"

            add_edge(
                child_id,
                target_id,
                inh.relationship_type,
                confidence,
                call_site_file_id=source_file_id,
                call_site_line=inh.line_number,
            )

        for call in res.calls:
            if call.callee_name in _IGNORED_BUILTIN_NAMES:
                continue
            caller_id = symbol_id_by_qname.get(call.caller_qualified_name)
            if caller_id is None:
                continue

            caller_sym = extracted_by_qname.get(call.caller_qualified_name)
            target_id = None
            confidence = "statically_confirmed"
            resolution_note = ""

            # 1. Enclosing class method calls: self.foo() / cls.foo() / this.foo()
            if (
                call.callee_qualifier in {"self", "cls", "this"}
                and caller_sym is not None
                and caller_sym.parent_qualified_name in class_methods
            ):
                target_id = class_methods[caller_sym.parent_qualified_name].get(call.callee_name)
                resolution_note = "enclosing_class_method"

            # 2. Explicit module-qualified call: auth.verify_token()
            if (
                target_id is None
                and call.callee_qualifier
                and call.callee_qualifier in imported_mods
            ):
                target_mod_path = imported_mods[call.callee_qualifier]
                target_id = file_local_symbols.get(target_mod_path, {}).get(call.callee_name)
                resolution_note = "imported_module_member"

            # 3. Direct imported symbol call: verify_token()
            if target_id is None and call.callee_qualifier is None:
                if call.callee_name in imported_syms:
                    target_id = imported_syms[call.callee_name]
                    resolution_note = "imported_symbol"
                elif call.callee_name in local_syms:
                    target_id = local_syms[call.callee_name]
                    resolution_note = "same_file_symbol"

            # 4. Inferred unambiguous repo-wide match (never fabricate ambiguous targets)
            if target_id is None and len(call.callee_name) >= 3:
                candidates = repo_callables_by_name.get(call.callee_name, [])
                if len(candidates) == 1 and candidates[0] != caller_id:
                    target_id = candidates[0]
                    confidence = "inferred"
                    resolution_note = "unique_name_match"

            if target_id is not None:
                rel_type = "awaits" if call.is_async else "calls"
                add_edge(
                    caller_id,
                    target_id,
                    rel_type,
                    confidence,
                    is_async=call.is_async,
                    call_site_file_id=source_file_id,
                    call_site_line=call.line_number,
                    metadata={"expression": call.full_expression, "resolution": resolution_note},
                )

    return GraphBuildResult(symbols=symbol_rows, relationships=relationship_rows)
