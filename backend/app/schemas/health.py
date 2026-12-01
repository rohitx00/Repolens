"""Schemas for Phase 1 service and database health endpoints."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Basic application liveness response."""

    status: Literal["ok"]
    app_name: str
    version: str
    environment: str
    timestamp: datetime


class DatabaseHealthResponse(BaseModel):
    """Database connectivity and pgvector readiness response."""

    status: Literal["ok", "degraded", "unavailable"]
    connected: bool
    pgvector_enabled: bool
    detail: str | None = None
    timestamp: datetime
