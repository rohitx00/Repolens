"""Pydantic schemas for Phase 8 Code Quality & Refactoring Advisor endpoints."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class ComplexityHotspotResponse(BaseModel):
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
    severity: Literal["high", "medium", "low"]
    recommendation: str


class CouplingSmellResponse(BaseModel):
    """Detected circular import or high-coupling architectural smell."""

    smell_type: Literal["circular_import", "high_fan_out", "high_fan_in"]
    severity: Literal["high", "medium", "low"]
    confidence_level: Literal["statically_confirmed", "inferred"]
    title: str
    description: str
    involved_files: list[str]
    recommendation: str


class DeadCodeCandidateResponse(BaseModel):
    """Unreferenced non-entry symbol inferred as a dead-code candidate."""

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


class CodeQualityOverviewResponse(BaseModel):
    """Complete code quality, hotspot, coupling, and dead-code overview for a repository."""

    repository_id: UUID
    quality_score: int = Field(ge=0, le=100)
    grade: Literal["A", "B", "C", "D", "F"]
    analyzed_code_files: int
    total_symbols_evaluated: int
    docstring_coverage_pct: float
    circular_import_count: int
    high_complexity_count: int
    dead_code_candidate_count: int
    complexity_hotspots: list[ComplexityHotspotResponse]
    coupling_smells: list[CouplingSmellResponse]
    dead_code_candidates: list[DeadCodeCandidateResponse]
    top_recommendations: list[str]


class RefactorPlanRequest(BaseModel):
    """Request payload to generate a refactoring plan for a symbol or file."""

    symbol_id: UUID | None = None
    file_path: str | None = Field(default=None, max_length=1024)
    goal: str | None = Field(default=None, max_length=400)


class RefactorPlanResponse(BaseModel):
    """Actionable plain-text refactoring plan anchored to a repository symbol or file."""

    repository_id: UUID
    target_file_path: str
    target_symbol_name: str | None = None
    start_line: int
    end_line: int
    line_span: int
    branch_count: int
    incoming_callers: list[str]
    outgoing_dependencies: list[str]
    summary: str
    refactor_steps: list[str]
    risk_notes: list[str]
    model_used: str | None = None
