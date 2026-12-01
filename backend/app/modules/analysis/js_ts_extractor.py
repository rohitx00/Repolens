"""Tree-sitter AST extractor for JavaScript, JSX, TypeScript, and TSX files."""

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


def _strip_quotes(raw: str) -> str:
    trimmed = raw.strip()
    if len(trimmed) >= 2 and trimmed[0] == trimmed[-1] and trimmed[0] in {"'", '"', "`"}:
        return trimmed[1:-1]
    return trimmed


def _extract_js_signature(node: Any, source_bytes: bytes) -> str:
    body_node = node.child_by_field_name("body")
    if body_node is not None:
        header = source_bytes[node.start_byte : body_node.start_byte].decode(
            "utf-8", errors="replace"
        )
        return clean_signature(header)
    return clean_signature(node_text(source_bytes, node).splitlines()[0])


def _is_async_node(node: Any) -> bool:
    return any(child.type == "async" for child in node.children)


def parse_js_ts_file(file_path: str, language: str, source_code: str) -> FileParseResult:
    """Parse a JS/JSX/TS/TSX source file using Tree-sitter and extract symbols & edges."""
    source_bytes = source_code.encode("utf-8", errors="replace")
    parser = create_parser(language)
    tree = parser.parse(source_bytes)
    total_lines = max(1, len(source_code.splitlines()))

    result = FileParseResult(file_path=file_path, language=language)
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
            metadata={"language": language},
        )
    )

    def handle_import(node: Any) -> None:
        line_no = node.start_point[0] + 1
        source_node = node.child_by_field_name("source")
        if source_node is None:
            return
        module_spec = _strip_quotes(node_text(source_bytes, source_node))
        if not module_spec:
            return

        imported_names: list[tuple[str, str]] = []
        for child in node.named_children:
            if child.type != "import_clause":
                continue
            for clause_child in child.named_children:
                if clause_child.type == "identifier":
                    local_name = node_text(source_bytes, clause_child).strip()
                    imported_names.append(("default", local_name))
                elif clause_child.type == "namespace_import":
                    ident = next(
                        (c for c in clause_child.named_children if c.type == "identifier"), None
                    )
                    if ident is not None:
                        imported_names.append(("*", node_text(source_bytes, ident).strip()))
                elif clause_child.type == "named_imports":
                    for spec in clause_child.named_children:
                        if spec.type != "import_specifier":
                            continue
                        orig_node = spec.child_by_field_name("name")
                        alias_node = spec.child_by_field_name("alias")
                        if orig_node is not None:
                            orig = node_text(source_bytes, orig_node).strip()
                            alias = (
                                node_text(source_bytes, alias_node).strip()
                                if alias_node is not None
                                else orig
                            )
                            imported_names.append((orig, alias))

        is_relative = module_spec.startswith(".")
        result.imports.append(
            ExtractedImport(
                source_qualified_name=file_path,
                module_specifier=module_spec,
                imported_names=imported_names,
                line_number=line_no,
                is_relative=is_relative,
            )
        )

    def handle_call(node: Any, caller_qname: str) -> None:
        func_node = node.child_by_field_name("function")
        if func_node is None:
            return

        full_expr = node_text(source_bytes, func_node).strip()
        callee_name = ""
        callee_qualifier: str | None = None

        if func_node.type == "identifier":
            callee_name = full_expr
            if callee_name == "require":
                args_node = node.child_by_field_name("arguments")
                if args_node is not None and args_node.named_children:
                    first_arg = args_node.named_children[0]
                    if first_arg.type == "string":
                        mod_spec = _strip_quotes(node_text(source_bytes, first_arg))
                        if mod_spec:
                            result.imports.append(
                                ExtractedImport(
                                    source_qualified_name=file_path,
                                    module_specifier=mod_spec,
                                    imported_names=[("*", "*")],
                                    line_number=node.start_point[0] + 1,
                                    is_relative=mod_spec.startswith("."),
                                )
                            )
                return
        elif func_node.type == "member_expression":
            prop_node = func_node.child_by_field_name("property")
            obj_node = func_node.child_by_field_name("object")
            if prop_node is not None:
                callee_name = node_text(source_bytes, prop_node).strip()
            if obj_node is not None:
                callee_qualifier = node_text(source_bytes, obj_node).strip()
        else:
            return

        if not callee_name:
            return

        is_async = node.parent is not None and node.parent.type == "await_expression"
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

    def handle_class_heritage(class_qname: str, heritage_node: Any) -> None:
        for child in heritage_node.named_children:
            if child.type == "extends_clause":
                for target in child.named_children:
                    base_name = node_text(source_bytes, target).strip().split("<")[0].strip()
                    if base_name:
                        result.inheritances.append(
                            ExtractedInheritance(
                                child_qualified_name=class_qname,
                                base_name=base_name,
                                relationship_type="inherits",
                                line_number=child.start_point[0] + 1,
                            )
                        )
            elif child.type == "implements_clause":
                for target in child.named_children:
                    iface_name = node_text(source_bytes, target).strip().split("<")[0].strip()
                    if iface_name:
                        result.inheritances.append(
                            ExtractedInheritance(
                                child_qualified_name=class_qname,
                                base_name=iface_name,
                                relationship_type="implements",
                                line_number=child.start_point[0] + 1,
                            )
                        )

    def visit(
        node: Any,
        parent_qname: str,
        caller_qname: str,
        exported: bool = False,
    ) -> None:
        node_type = node.type

        if node_type == "import_statement":
            handle_import(node)
            return

        if node_type == "export_statement":
            for child in node.named_children:
                visit(child, parent_qname, caller_qname, exported=True)
            return

        if node_type == "interface_declaration":
            name_node = node.child_by_field_name("name")
            if name_node is None:
                return
            iface_name = node_text(source_bytes, name_node).strip()
            iface_qname = f"{parent_qname}::{iface_name}"
            result.symbols.append(
                ExtractedSymbol(
                    symbol_type="interface",
                    name=iface_name,
                    qualified_name=iface_qname,
                    parent_qualified_name=parent_qname,
                    start_line=node.start_point[0] + 1,
                    end_line=max(node.start_point[0] + 1, node.end_point[0] + 1),
                    signature=_extract_js_signature(node, source_bytes),
                    is_exported=exported,
                )
            )
            return

        if node_type == "class_declaration":
            name_node = node.child_by_field_name("name")
            if name_node is None:
                return
            class_name = node_text(source_bytes, name_node).strip()
            class_qname = f"{parent_qname}::{class_name}"
            body_node = node.child_by_field_name("body")

            for child in node.named_children:
                if child.type == "class_heritage":
                    handle_class_heritage(class_qname, child)

            result.symbols.append(
                ExtractedSymbol(
                    symbol_type="class",
                    name=class_name,
                    qualified_name=class_qname,
                    parent_qualified_name=parent_qname,
                    start_line=node.start_point[0] + 1,
                    end_line=max(node.start_point[0] + 1, node.end_point[0] + 1),
                    signature=_extract_js_signature(node, source_bytes),
                    is_exported=exported,
                )
            )
            if body_node is not None:
                for child in body_node.named_children:
                    visit(child, class_qname, class_qname, False)
            return

        if node_type == "method_definition":
            name_node = node.child_by_field_name("name")
            if name_node is None:
                return
            method_name = node_text(source_bytes, name_node).strip()
            method_qname = f"{parent_qname}.{method_name}"
            is_async = _is_async_node(node)
            body_node = node.child_by_field_name("body")

            result.symbols.append(
                ExtractedSymbol(
                    symbol_type="method",
                    name=method_name,
                    qualified_name=method_qname,
                    parent_qualified_name=parent_qname,
                    start_line=node.start_point[0] + 1,
                    end_line=max(node.start_point[0] + 1, node.end_point[0] + 1),
                    signature=_extract_js_signature(node, source_bytes),
                    is_exported=False,
                    is_async=is_async,
                    metadata={"is_async": is_async},
                )
            )
            if body_node is not None:
                for child in body_node.named_children:
                    visit(child, method_qname, method_qname, False)
            return

        if node_type in {"function_declaration", "generator_function_declaration"}:
            name_node = node.child_by_field_name("name")
            if name_node is None:
                return
            fn_name = node_text(source_bytes, name_node).strip()
            fn_qname = f"{parent_qname}::{fn_name}"
            is_async = _is_async_node(node)
            body_node = node.child_by_field_name("body")

            result.symbols.append(
                ExtractedSymbol(
                    symbol_type="function",
                    name=fn_name,
                    qualified_name=fn_qname,
                    parent_qualified_name=parent_qname,
                    start_line=node.start_point[0] + 1,
                    end_line=max(node.start_point[0] + 1, node.end_point[0] + 1),
                    signature=_extract_js_signature(node, source_bytes),
                    is_exported=exported,
                    is_async=is_async,
                    metadata={"is_async": is_async},
                )
            )
            if body_node is not None:
                for child in body_node.named_children:
                    visit(child, fn_qname, fn_qname, False)
            return

        if node_type in {"lexical_declaration", "variable_declaration"}:
            for declarator in node.named_children:
                if declarator.type != "variable_declarator":
                    continue
                name_node = declarator.child_by_field_name("name")
                value_node = declarator.child_by_field_name("value")
                if (
                    name_node is not None
                    and value_node is not None
                    and value_node.type in {"arrow_function", "function_expression"}
                ):
                    fn_name = node_text(source_bytes, name_node).strip()
                    fn_qname = f"{parent_qname}::{fn_name}"
                    is_async = _is_async_node(value_node)
                    body_node = value_node.child_by_field_name("body")
                    result.symbols.append(
                        ExtractedSymbol(
                            symbol_type="function",
                            name=fn_name,
                            qualified_name=fn_qname,
                            parent_qualified_name=parent_qname,
                            start_line=declarator.start_point[0] + 1,
                            end_line=max(
                                declarator.start_point[0] + 1,
                                value_node.end_point[0] + 1,
                            ),
                            signature=clean_signature(
                                f"const {fn_name} = "
                                f"{_extract_js_signature(value_node, source_bytes)}"
                            ),
                            is_exported=exported,
                            is_async=is_async,
                            metadata={"is_async": is_async},
                        )
                    )
                    if body_node is not None:
                        for child in body_node.named_children:
                            visit(child, fn_qname, fn_qname, False)
                    continue
                visit(declarator, parent_qname, caller_qname, False)
            return

        if node_type == "call_expression":
            handle_call(node, caller_qname)

        for child in node.named_children:
            visit(child, parent_qname, caller_qname, False)

    for child in tree.root_node.named_children:
        visit(child, file_path, file_path, False)

    return result
