"""API v1 endpoints for Phase 6 Contribution Intelligence."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.repository import Repository
from app.modules.contribution.guidelines_analyzer import build_contribution_overview
from app.modules.contribution.impact_analyzer import analyze_contribution_task
from app.schemas.contribution import (
    AffectedDependencyResponse,
    ContributionOverviewResponse,
    ContributionTaskAnalysisResponse,
    ContributionTaskRequest,
    GuidelineDocResponse,
    MatchedSymbolResponse,
    ModuleResponsibilityResponse,
    RelatedTestResponse,
    RelevantFileResponse,
    StarterEntryPointResponse,
)

router = APIRouter(prefix="/repositories", tags=["Contribution Intelligence"])
DbSession = Annotated[Session, Depends(get_db)]


def _get_repo_or_404(db: Session, repo_id: UUID) -> Repository:
    repo = db.get(Repository, repo_id)
    if repo is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Repository '{repo_id}' not found.",
        )
    return repo


@router.get(
    "/{repo_id}/contribution/overview",
    response_model=ContributionOverviewResponse,
    summary="Analyze contribution guidelines, module roles, tests, and starter entry points",
)
def get_contribution_overview(
    repo_id: UUID,
    db: DbSession,
) -> ContributionOverviewResponse:
    """Return read-only onboarding guidance, docs, module roles, and test inventory."""
    repo = _get_repo_or_404(db, repo_id)
    overview = build_contribution_overview(db, repo)
    return ContributionOverviewResponse(
        repository_id=repo.id,
        has_contributing_guide=overview.has_contributing_guide,
        guideline_docs=[
            GuidelineDocResponse(
                file_path=doc.file_path,
                doc_type=doc.doc_type,
                title=doc.title,
                excerpt=doc.excerpt,
                line_count=doc.line_count,
            )
            for doc in overview.guideline_docs
        ],
        reference_commands=overview.reference_commands,
        module_responsibilities=[
            ModuleResponsibilityResponse(
                module_key=mod.module_key,
                role=mod.role,
                file_count=mod.file_count,
                symbol_count=mod.symbol_count,
                key_files=mod.key_files,
            )
            for mod in overview.module_responsibilities
        ],
        starter_entry_points=[
            StarterEntryPointResponse(
                symbol_id=ep.symbol_id,
                name=ep.name,
                qualified_name=ep.qualified_name,
                symbol_type=ep.symbol_type,
                file_path=ep.file_path,
                start_line=ep.start_line,
                end_line=ep.end_line,
                signature=ep.signature,
            )
            for ep in overview.starter_entry_points
        ],
        test_files=overview.test_files,
    )


@router.post(
    "/{repo_id}/contribution/analyze-task",
    response_model=ContributionTaskAnalysisResponse,
    summary="Map a feature or bug description to relevant files, dependencies, and tests",
)
def analyze_task_impact(
    repo_id: UUID,
    payload: ContributionTaskRequest,
    db: DbSession,
) -> ContributionTaskAnalysisResponse:
    """Identify candidate files, affected graph dependencies, and related tests for a task."""
    repo = _get_repo_or_404(db, repo_id)
    result = analyze_contribution_task(
        db,
        repo,
        payload.task_description,
        issue_title=payload.issue_title,
        max_results=payload.max_results,
    )
    return ContributionTaskAnalysisResponse(
        repository_id=repo.id,
        task_description=result.task_description,
        relevant_files=[
            RelevantFileResponse(
                file_id=item.file_id,
                file_path=item.file_path,
                language=item.language,
                line_count=item.line_count,
                relevance_score=item.relevance_score,
                reasons=item.reasons,
                matched_symbols=[
                    MatchedSymbolResponse(
                        symbol_id=sym.symbol_id,
                        name=sym.name,
                        symbol_type=sym.symbol_type,
                        start_line=sym.start_line,
                        end_line=sym.end_line,
                    )
                    for sym in item.matched_symbols
                ],
            )
            for item in result.relevant_files
        ],
        affected_dependencies=[
            AffectedDependencyResponse(
                direction=dep.direction,
                source_file_path=dep.source_file_path,
                target_file_path=dep.target_file_path,
                source_symbol_name=dep.source_symbol_name,
                target_symbol_name=dep.target_symbol_name,
                relationship_type=dep.relationship_type,
                confidence_level=dep.confidence_level,
                is_async=dep.is_async,
                call_site_line=dep.call_site_line,
            )
            for dep in result.affected_dependencies
        ],
        related_tests=[
            RelatedTestResponse(
                file_path=test.file_path,
                line_count=test.line_count,
                confidence_level=test.confidence_level,
                match_reason=test.match_reason,
            )
            for test in result.related_tests
        ],
        guidance_summary=result.guidance_summary,
        suggested_steps=result.suggested_steps,
        model_used=result.model_used,
    )
