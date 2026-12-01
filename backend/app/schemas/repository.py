"""Pydantic schemas for repository ingestion, listing, and file inspection."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class RepositorySubmitRequest(BaseModel):
    """Request payload to submit a public GitHub repository URL for ingestion."""

    url: str = Field(
        ...,
        min_length=1,
        max_length=1024,
        examples=["https://github.com/fastapi/fastapi"],
    )


class RepositorySummaryResponse(BaseModel):
    """Repository summary representation returned by listing and submission endpoints."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    owner: str
    name: str
    full_name: str
    url: str
    description: str | None
    default_branch: str
    analyzed_commit_sha: str | None
    analysis_status: str
    error_message: str | None
    primary_language: str | None
    total_files: int
    total_size_bytes: int
    last_analyzed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class RepositoryDetailResponse(RepositorySummaryResponse):
    """Detailed repository view including language breakdown and ignored file count."""

    language_breakdown: dict[str, int]
    ignored_files_count: int


class RepositoryListResponse(BaseModel):
    """Collection wrapper for repositories."""

    items: list[RepositorySummaryResponse]
    total: int


class RepositoryFileResponse(BaseModel):
    """Metadata for a single scanned file inside a repository."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    file_path: str
    file_name: str
    extension: str | None
    language: str | None
    size_bytes: int
    line_count: int
    content_hash: str | None
    is_ignored: bool
    ignore_reason: str | None


class RepositoryFileListResponse(BaseModel):
    """Collection wrapper for repository files."""

    items: list[RepositoryFileResponse]
    total: int


class RepositoryFileContentResponse(BaseModel):
    """UTF-8 source content for a single non-ignored repository file."""

    file_path: str
    language: str | None
    line_count: int
    size_bytes: int
    content: str
