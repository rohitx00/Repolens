"""Pydantic schemas for Phase 6 Contribution Intelligence endpoints."""

from uuid import UUID

from pydantic import BaseModel, Field


class GuidelineDocResponse(BaseModel):
    """Detected contribution or onboarding document."""

    file_path: str
    doc_type: str
    title: str
    excerpt: str
    line_count: int


class ModuleResponsibilityResponse(BaseModel):
    """Summary of an architectural module's role and key files."""

    module_key: str
    role: str
    file_count: int
    symbol_count: int
    key_files: list[str]


class StarterEntryPointResponse(BaseModel):
    """Recommended code entry point for newcomers."""

    symbol_id: UUID
    name: str
    qualified_name: str
    symbol_type: str
    file_path: str
    start_line: int
    end_line: int
    signature: str | None = None


class ContributionOverviewResponse(BaseModel):
    """Onboarding and contribution guidance overview for a repository."""

    repository_id: UUID
    has_contributing_guide: bool
    guideline_docs: list[GuidelineDocResponse]
    reference_commands: list[str]
    module_responsibilities: list[ModuleResponsibilityResponse]
    starter_entry_points: list[StarterEntryPointResponse]
    test_files: list[str]


class ContributionTaskRequest(BaseModel):
    """Task, feature, or bug description to map onto repository components."""

    task_description: str = Field(..., min_length=3, max_length=4000)
    issue_title: str | None = Field(default=None, max_length=255)
    max_results: int = Field(default=8, ge=1, le=20)


class MatchedSymbolResponse(BaseModel):
    """Symbol matched inside a relevant file."""

    symbol_id: UUID
    name: str
    symbol_type: str
    start_line: int
    end_line: int


class RelevantFileResponse(BaseModel):
    """Repository file identified as relevant to the contribution task."""

    file_id: UUID
    file_path: str
    language: str | None = None
    line_count: int
    relevance_score: float
    reasons: list[str]
    matched_symbols: list[MatchedSymbolResponse]


class AffectedDependencyResponse(BaseModel):
    """Dependency or dependent component potentially impacted by the task."""

    direction: str
    source_file_path: str
    target_file_path: str
    source_symbol_name: str
    target_symbol_name: str
    relationship_type: str
    confidence_level: str
    is_async: bool
    call_site_line: int | None = None


class RelatedTestResponse(BaseModel):
    """Test file potentially affected by changes to the relevant files."""

    file_path: str
    line_count: int
    confidence_level: str
    match_reason: str


class ContributionTaskAnalysisResponse(BaseModel):
    """Complete task-to-code impact and contribution guidance response."""

    repository_id: UUID
    task_description: str
    relevant_files: list[RelevantFileResponse]
    affected_dependencies: list[AffectedDependencyResponse]
    related_tests: list[RelatedTestResponse]
    guidance_summary: str
    suggested_steps: list[str]
    model_used: str | None = None
