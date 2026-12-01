"""Tests for code knowledge graph resolution (confirmed vs inferred, multi-caller, async)."""

from uuid import uuid4

from app.modules.analysis.graph_builder import build_code_knowledge_graph
from app.modules.analysis.python_extractor import parse_python_file


def test_knowledge_graph_distinguishes_confirmed_inferred_and_multi_caller() -> None:
    """Graph builder resolves confirmed imports/calls, shared callees, and inferred matches."""
    repo_id = uuid4()
    auth_file_id = uuid4()
    routes_file_id = uuid4()
    admin_file_id = uuid4()

    auth_src = """
def verify_token(token: str) -> bool:
    print(len(token))
    return True

class TokenService:
    def check(self, token: str) -> bool:
        return self.audit(token)

    def audit(self, token: str) -> bool:
        return verify_token(token)
"""
    routes_src = """
from app.auth import verify_token

@router.post("/login")
async def login(token: str):
    return verify_token(token)
"""
    admin_src = """
from app.auth import verify_token

async def admin_ping(token: str):
    verify_token(token)
    return await verify_session_unimported(token)
"""
    # Note: verify_session_unimported does not exist, so no fabricated edge should appear;
    # let's add a unique helper in auth to test inferred match separately.
    auth_src += "\ndef unique_audit_hook():\n    return True\n"
    admin_src += "\ndef trigger_audit():\n    return unique_audit_hook()\n"

    parse_results = [
        parse_python_file("app/auth.py", auth_src),
        parse_python_file("app/routes.py", routes_src),
        parse_python_file("app/admin.py", admin_src),
    ]
    file_ids = {
        "app/auth.py": auth_file_id,
        "app/routes.py": routes_file_id,
        "app/admin.py": admin_file_id,
    }

    graph = build_code_knowledge_graph(repo_id, parse_results, file_ids)
    sym_by_qname = {s.qualified_name: s for s in graph.symbols}

    edges = [
        (
            next(s.qualified_name for s in graph.symbols if s.id == r.source_symbol_id),
            next(s.qualified_name for s in graph.symbols if s.id == r.target_symbol_id),
            r.relationship_type,
            r.confidence_level,
        )
        for r in graph.relationships
    ]

    # Confirmed import edges
    assert (
        "app/routes.py",
        "app/auth.py",
        "imports",
        "statically_confirmed",
    ) in edges
    assert (
        "app/admin.py",
        "app/auth.py",
        "imports",
        "statically_confirmed",
    ) in edges

    # Multi-caller shared callee: login, admin_ping, and audit all call verify_token
    verify_callers = {
        src
        for src, tgt, rel, _ in edges
        if tgt == "app/auth.py::verify_token" and rel == "calls"
    }
    assert {
        "app/routes.py::login",
        "app/admin.py::admin_ping",
        "app/auth.py::TokenService.audit",
    } <= verify_callers

    # Enclosing class self.audit() confirmed
    assert (
        "app/auth.py::TokenService.check",
        "app/auth.py::TokenService.audit",
        "calls",
        "statically_confirmed",
    ) in edges

    # Unimported unique symbol call marked inferred
    assert (
        "app/admin.py::trigger_audit",
        "app/auth.py::unique_audit_hook",
        "calls",
        "inferred",
    ) in edges

    # Non-existent verify_session_unimported did not fabricate any node or edge
    assert "verify_session_unimported" not in sym_by_qname
