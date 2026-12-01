"""Tests for Python and JS/TS Tree-sitter AST extractors."""

from app.modules.analysis.js_ts_extractor import parse_js_ts_file
from app.modules.analysis.python_extractor import parse_python_file


def test_python_extractor_extracts_classes_methods_endpoints_imports_and_calls() -> None:
    """Python extractor captures classes, methods, async endpoints, imports, and awaits."""
    source = '''
from .utils import verify_token as check_token
import app.services.audit

class BaseService:
    pass

class AuthService(BaseService):
    """Handles authentication workflows."""

    def validate(self, token: str) -> bool:
        return check_token(token)

    async def authenticate(self, token: str) -> bool:
        return self.validate(token)

@router.post("/login")
async def login_endpoint(token: str) -> dict:
    """Login API route."""
    ok = await service.authenticate(token)
    return {"ok": ok}
'''
    parsed = parse_python_file("app/auth.py", source)
    by_qname = {sym.qualified_name: sym for sym in parsed.symbols}

    assert "app/auth.py" in by_qname
    assert by_qname["app/auth.py"].symbol_type == "file"

    auth_cls = by_qname["app/auth.py::AuthService"]
    assert auth_cls.symbol_type == "class"
    assert auth_cls.docstring == "Handles authentication workflows."

    validate_method = by_qname["app/auth.py::AuthService.validate"]
    assert validate_method.symbol_type == "method"
    assert validate_method.parent_qualified_name == "app/auth.py::AuthService"

    auth_method = by_qname["app/auth.py::AuthService.authenticate"]
    assert auth_method.is_async is True

    endpoint = by_qname["app/auth.py::login_endpoint"]
    assert endpoint.symbol_type == "endpoint"
    assert endpoint.is_async is True
    assert endpoint.metadata["http_method"] == "POST"
    assert endpoint.metadata["route_path"] == "/login"

    assert len(parsed.imports) == 2
    assert parsed.imports[0].is_relative is True
    assert parsed.imports[0].imported_names == [("verify_token", "check_token")]

    assert len(parsed.inheritances) == 1
    assert parsed.inheritances[0].base_name == "BaseService"

    calls_by_expr = {c.full_expression: c for c in parsed.calls}
    assert calls_by_expr["check_token"].caller_qualified_name == "app/auth.py::AuthService.validate"
    assert calls_by_expr["self.validate"].callee_qualifier == "self"
    assert calls_by_expr["service.authenticate"].is_async is True


def test_js_ts_extractor_extracts_interfaces_classes_arrows_and_imports() -> None:
    """TypeScript/TSX extractor captures interfaces, classes, methods, arrows, and imports."""
    source = """
import DefaultClient, { fetchUser as loadUser } from "./client";
const fs = require("fs");

export interface UserSession {
  id: string;
}

export class SessionManager extends BaseManager implements UserSession {
  id = "1";

  async refresh(token: string) {
    return await loadUser(token);
  }
}

export const handleLogin = async (token: string) => {
  return this.helper(token);
};
"""
    parsed = parse_js_ts_file("src/session.tsx", "TSX", source)
    by_qname = {sym.qualified_name: sym for sym in parsed.symbols}

    assert by_qname["src/session.tsx::UserSession"].symbol_type == "interface"
    assert by_qname["src/session.tsx::UserSession"].is_exported is True

    cls = by_qname["src/session.tsx::SessionManager"]
    assert cls.symbol_type == "class"
    assert cls.is_exported is True

    method = by_qname["src/session.tsx::SessionManager.refresh"]
    assert method.symbol_type == "method"
    assert method.is_async is True

    arrow = by_qname["src/session.tsx::handleLogin"]
    assert arrow.symbol_type == "function"
    assert arrow.is_exported is True
    assert arrow.is_async is True

    import_specs = {imp.module_specifier: imp for imp in parsed.imports}
    assert "./client" in import_specs
    assert ("default", "DefaultClient") in import_specs["./client"].imported_names
    assert ("fetchUser", "loadUser") in import_specs["./client"].imported_names
    assert "fs" in import_specs

    inh_types = {(i.base_name, i.relationship_type) for i in parsed.inheritances}
    assert ("BaseManager", "inherits") in inh_types
    assert ("UserSession", "implements") in inh_types

    load_call = next(c for c in parsed.calls if c.callee_name == "loadUser")
    assert load_call.is_async is True
    assert load_call.caller_qualified_name == "src/session.tsx::SessionManager.refresh"
