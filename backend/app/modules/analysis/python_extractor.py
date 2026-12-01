"""Tree-sitter AST extractor for Python source files."""

import re
from pathlib import Path
from typing import Any

from app.modules.analysis.extractor_base import (
    ExtractedCall,
    ExtractedImport,
    ExtractedInheritance,
    ExtractedSymbol,
    FileParseResult,
    clean_signature,
    node_text,
)
from app.modules.analysis.parser_registry import create_parser

_ROUTE_DECORATOR_RE = re.compile(
    r"^@(?:[A-Za-z_][A-Za-z0-9_]*\.)?(get|post|put|patch|delete|options|head|route|api_route)\((.*)\)$",
    re.DOTALL,
)
_STRING_ARG_RE = re.compile(r"""['"]([^'"]+)['"]""")


def _extract_docstring(body_node: Any, source_bytes: bytes) -> str | None:
    if body_node is None or not body_node.named_children:
        return None
    first_stmt = body_node.named_children[0]
    if first_stmt.type != "expression_statement" or not first_stmt.named_children:
        return None
    expr = first_stmt.named_children[0]
    if expr.type != "string":
        return None
    raw = node_text(source_bytes, expr).strip()
    for quote in ('"""', "'''", '"', "'"):
        if raw.startswith(quote) and raw.endswith(quote) and len(raw) >= 2 * len(quote):
            return raw[len(quote) : -len(quote)].strip()
    return raw


def _parse_route_decorator(decorators: list[str]) -> tuple[str, str] | None:
    for dec in decorators:
        match = _ROUTE_DECORATOR_RE.match(dec.strip())
        if match:
            http_method = match.group(1).upper()
            arg_match = _STRING_ARG_RE.search(match.group(2))
            route_path = arg_match.group(1) if arg_match else "/"
            return http_method, route_path
    return None


def _extract_python_signature(func_node: Any, source_bytes: bytes) -> str:
    body_node = func_node.child_by_field_name("body")
    if body_node is not None:
        header = source_bytes[func_node.start_byte : body_node.start_byte].decode(
            "utf-8", errors="replace"
        )
        return clean_signature(header.rstrip().rstrip(":"))
    return clean_signature(node_text(source_bytes, func_node).splitlines()[0])


def parse_python_file(file_path: str, source_code: str) -> FileParseResult:
    """Parse a Python source file using Tree-sitter and extract symbols & edges."""
    source_bytes = source_code.encode("utf-8", errors="replace")
    parser = create_parser("Python")
    tree = parser.parse(source_bytes)
    total_lines = max(1, len(source_code.splitlines()))

    result = FileParseResult(file_path=file_path, language="Python")
    file_name = Path(file_path).name
    result.symbols.append(
        ExtractedSymbol(
            symbol_type="file",
            name=file_name,
            qualified_name=file_path,
            parent_qualified_name=None,
            start_line=1,
            end_line=total_lines,
            is_exported=True,
            metadata={"language": "Python"},
        )
    )

    def handle_import_statement(node: Any, scope_qname: str) -> None:
        line_no = node.start_point[0] + 1
        for child in node.named_children:
            if child.type == "dotted_name":
                mod = node_text(source_bytes, child).strip()
                result.imports.append(
                    ExtractedImport(
                        source_qualified_name=scope_qname,
                        module_specifier=mod,
                        imported_names=[(mod, mod.split(".")[0])],
                        line_number=line_no,
                    )
                )
            elif child.type == "aliased_import":
                name_node = child.child_by_field_name("name")
                alias_node = child.child_by_field_name("alias")
                if name_node is not None:
                    mod = node_text(source_bytes, name_node).strip()
                    alias = (
                        node_text(source_bytes, alias_node).strip()
                        if alias_node is not None
                        else mod.split(".")[0]
                    )
                    result.imports.append(
                        ExtractedImport(
                            source_qualified_name=scope_qname,
                            module_specifier=mod,
                            imported_names=[(mod, alias)],
                            line_number=line_no,
                        )
                    )

    def handle_import_from(node: Any, scope_qname: str) -> None:
        line_no = node.start_point[0] + 1
        mod_node = node.child_by_field_name("module_name")
        module_specifier = ""
        is_relative = False
        relative_level = 0

        if mod_node is not None:
            raw_mod = node_text(source_bytes, mod_node).strip()
            stripped = raw_mod.lstrip(".")
            relative_level = len(raw_mod) - len(stripped)
            is_relative = relative_level > 0
            module_specifier = stripped

        imported_names: list[tuple[str, str]] = []
        for child in node.named_children:
            if child == mod_node:
                continue
            if child.type == "dotted_name":
                sym_name = node_text(source_bytes, child).strip()
                imported_names.append((sym_name, sym_name))
            elif child.type == "aliased_import":
                orig_node = child.child_by_field_name("name")
                alias_node = child.child_by_field_name("alias")
                if orig_node is not None:
                    orig = node_text(source_bytes, orig_node).strip()
                    alias = (
                        node_text(source_bytes, alias_node).strip()
                        if alias_node is not None
                        else orig
                    )
                    imported_names.append((orig, alias))
            elif child.type == "wildcard_import":
                imported_names.append(("*", "*"))

        result.imports.append(
            ExtractedImport(
                source_qualified_name=scope_qname,
                module_specifier=module_specifier,
                imported_names=imported_names,
                line_number=line_no,
                is_relative=is_relative,
                relative_level=relative_level,
            )
        )

    def handle_call(node: Any, caller_qname: str) -> None:
        func_node = node.child_by_field_name("function")
        if func_node is None:
            return

        callee_name = ""
        callee_qualifier: str | None = None
        full_expr = node_text(source_bytes, func_node).strip()

        if func_node.type == "identifier":
            callee_name = full_expr
        elif func_node.type == "attribute":
            attr_node = func_node.child_by_field_name("attribute")
            obj_node = func_node.child_by_field_name("object")
            if attr_node is not None:
                callee_name = node_text(source_bytes, attr_node).strip()
            if obj_node is not None:
                callee_qualifier = node_text(source_bytes, obj_node).strip()
        else:
            return

        if not callee_name:
            return

        is_async = node.parent is not None and node.parent.type == "await"
        result.calls.append(
            ExtractedCall(
                caller_qualified_name=caller_qname,
                callee_name=callee_name,
                callee_qualifier=callee_qualifier,
                full_expression=full_expr,
                line_number=node.start_point[0] + 1,
                is_async=is_async,
            )
        )

    def visit(
        node: Any,
        parent_qname: str,
        caller_qname: str,
        in_class: bool,
        decorators: list[str] | None = None,
    ) -> None:
        node_type = node.type

        if node_type == "import_statement":
            handle_import_statement(node, file_path)
            return

        if node_type == "import_from_statement":
            handle_import_from(node, file_path)
            return

        if node_type == "decorated_definition":
            dec_texts = [
                node_text(source_bytes, c).strip()
                for c in node.named_children
                if c.type == "decorator"
            ]
            definition = node.child_by_field_name("definition")
            if definition is not None:
                visit(definition, parent_qname, caller_qname, in_class, decorators=dec_texts)
            return

        if node_type == "class_definition":
            name_node = node.child_by_field_name("name")
            if name_node is None:
                return
            class_name = node_text(source_bytes, name_node).strip()
            class_qname = f"{parent_qname}::{class_name}"
            body_node = node.child_by_field_name("body")

            super_node = node.child_by_field_name("superclasses")
            bases: list[str] = []
            if super_node is not None:
                for arg in super_node.named_children:
                    base_text = node_text(source_bytes, arg).strip()
                    if base_text:
                        base_short = base_text.split(".")[-1].split("[")[0].strip()
                        bases.append(base_short)
                        result.inheritances.append(
                            ExtractedInheritance(
                                child_qualified_name=class_qname,
                                base_name=base_short,
                                relationship_type="inherits",
                                line_number=node.start_point[0] + 1,
                            )
                        )

            sig = f"class {class_name}({', '.join(bases)})" if bases else f"class {class_name}"
            result.symbols.append(
                ExtractedSymbol(
                    symbol_type="class",
                    name=class_name,
                    qualified_name=class_qname,
                    parent_qualified_name=parent_qname,
                    start_line=node.start_point[0] + 1,
                    end_line=max(node.start_point[0] + 1, node.end_point[0] + 1),
                    signature=sig,
                    docstring=_extract_docstring(body_node, source_bytes),
                    is_exported=not class_name.startswith("_"),
                    metadata={"decorators": decorators or [], "bases": bases},
                )
            )
            if body_node is not None:
                for child in body_node.named_children:
                    visit(child, class_qname, class_qname, True)
            return

        if node_type == "function_definition":
            name_node = node.child_by_field_name("name")
            if name_node is None:
                return
            fn_name = node_text(source_bytes, name_node).strip()
            separator = "." if in_class else "::"
            fn_qname = f"{parent_qname}{separator}{fn_name}"
            body_node = node.child_by_field_name("body")

            is_async = any(c.type == "async" for c in node.children)
            route_info = _parse_route_decorator(decorators or [])
            if route_info is not None:
                symbol_type = "endpoint"
            elif in_class:
                symbol_type = "method"
            else:
                symbol_type = "function"

            metadata: dict[str, Any] = {
                "is_async": is_async,
                "decorators": decorators or [],
            }
            if route_info is not None:
                metadata["http_method"] = route_info[0]
                metadata["route_path"] = route_info[1]

            result.symbols.append(
                ExtractedSymbol(
                    symbol_type=symbol_type,
                    name=fn_name,
                    qualified_name=fn_qname,
                    parent_qualified_name=parent_qname,
                    start_line=node.start_point[0] + 1,
                    end_line=max(node.start_point[0] + 1, node.end_point[0] + 1),
                    signature=_extract_python_signature(node, source_bytes),
                    docstring=_extract_docstring(body_node, source_bytes),
                    is_exported=not fn_name.startswith("_"),
                    is_async=is_async,
                    metadata=metadata,
                )
            )
            if body_node is not None:
                for child in body_node.named_children:
                    visit(child, fn_qname, fn_qname, False)
            return

        if node_type == "call":
            handle_call(node, caller_qname)

        for child in node.named_children:
            visit(child, parent_qname, caller_qname, in_class)

    for child in tree.root_node.named_children:
        visit(child, file_path, file_path, False)

    return result
