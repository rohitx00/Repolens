"""API v1 endpoints for Phase 8 Code Quality & Refactoring Advisor."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.repository import Repository
from app.modules.quality.advisor import QualityTargetNotFoundError, build_refactor_plan
from app.modules.quality.analyzer import analyze_repository_quality
from app.schemas.quality import (
    CodeQualityOverviewResponse,
    ComplexityHotspotResponse,
    CouplingSmellResponse,
    DeadCodeCandidateResponse,
    RefactorPlanRequest,
    RefactorPlanResponse,
)

router = APIRouter(prefix="/repositories", tags=["Quality & Refactoring"])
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
    "/{repo_id}/quality/overview",
    response_model=CodeQualityOverviewResponse,
    summary="Compute code quality score, complexity hotspots, coupling smells, and dead-code hints",
)
def get_quality_overview(
    repo_id: UUID,
    db: DbSession,
) -> CodeQualityOverviewResponse:
    """Return deterministic code quality metrics and hotspots without executing repo code."""
    repo = _get_repo_or_404(db, repo_id)
    report = analyze_repository_quality(db, repo)
    return CodeQualityOverviewResponse(
        repository_id=repo.id,
        quality_score=report.quality_score,
        grade=report.grade,  # type: ignore[arg-type]
        analyzed_code_files=report.analyzed_code_files,
        total_symbols_evaluated=report.total_symbols_evaluated,
        docstring_coverage_pct=report.docstring_coverage_pct,
        circular_import_count=report.circular_import_count,
        high_complexity_count=report.high_complexity_count,
        dead_code_candidate_count=report.dead_code_candidate_count,
        complexity_hotspots=[
            ComplexityHotspotResponse(
                symbol_id=h.symbol_id,
                file_id=h.file_id,
                file_path=h.file_path,
                name=h.name,
                qualified_name=h.qualified_name,
                symbol_type=h.symbol_type,
                start_line=h.start_line,
                end_line=h.end_line,
                line_span=h.line_span,
                branch_count=h.branch_count,
                outgoing_calls=h.outgoing_calls,
                incoming_callers=h.incoming_callers,
                complexity_score=h.complexity_score,
                severity=h.severity,  # type: ignore[arg-type]
                recommendation=h.recommendation,
            )
            for h in report.complexity_hotspots
        ],
        coupling_smells=[
            CouplingSmellResponse(
                smell_type=s.smell_type,  # type: ignore[arg-type]
                severity=s.severity,  # type: ignore[arg-type]
                confidence_level=s.confidence_level,  # type: ignore[arg-type]
                title=s.title,
                description=s.description,
                involved_files=s.involved_files,
                recommendation=s.recommendation,
            )
            for s in report.coupling_smells
        ],
        dead_code_candidates=[
            DeadCodeCandidateResponse(
                symbol_id=d.symbol_id,
                file_path=d.file_path,
                name=d.name,
                qualified_name=d.qualified_name,
                symbol_type=d.symbol_type,
                start_line=d.start_line,
                end_line=d.end_line,
                line_span=d.line_span,
                confidence_level=d.confidence_level,
                caveat=d.caveat,
            )
            for d in report.dead_code_candidates
        ],
        top_recommendations=report.top_recommendations,
    )


@router.post(
    "/{repo_id}/quality/refactor-plan",
    response_model=RefactorPlanResponse,
    summary="Generate an evidence-grounded refactoring plan for a target symbol or file",
)
def generate_refactor_plan(
    repo_id: UUID,
    payload: RefactorPlanRequest,
    db: DbSession,
) -> RefactorPlanResponse:
    """Generate actionable plain-text refactoring guidance anchored to callers & source lines."""
    repo = _get_repo_or_404(db, repo_id)
    try:
        plan = build_refactor_plan(
            db,
            repo,
            symbol_id=payload.symbol_id,
            file_path=payload.file_path,
            goal=payload.goal,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
    except QualityTargetNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

    return RefactorPlanResponse(
        repository_id=repo.id,
        target_file_path=plan.target_file_path,
        target_symbol_name=plan.target_symbol_name,
        start_line=plan.start_line,
        end_line=plan.end_line,
        line_span=plan.line_span,
        branch_count=plan.branch_count,
        incoming_callers=plan.incoming_callers,
        outgoing_dependencies=plan.outgoing_dependencies,
        summary=plan.summary,
        refactor_steps=plan.refactor_steps,
        risk_notes=plan.risk_notes,
        model_used=plan.model_used,
    )
