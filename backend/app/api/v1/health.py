"""Health and readiness API endpoints."""

from datetime import UTC, datetime

from fastapi import APIRouter, status
from fastapi.responses import JSONResponse

from app.core.config import get_settings
from app.core.database import check_database_health
from app.schemas.health import DatabaseHealthResponse, HealthResponse

router = APIRouter(prefix="/health", tags=["Health"])


@router.get(
    "",
    response_model=HealthResponse,
    summary="Application liveness check",
)
def get_health() -> HealthResponse:
    """Return service liveness metadata without external dependencies."""
    settings = get_settings()
    return HealthResponse(
        status="ok",
        app_name=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        timestamp=datetime.now(UTC),
    )


@router.get(
    "/db",
    response_model=DatabaseHealthResponse,
    summary="PostgreSQL and pgvector readiness check",
    responses={
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "model": DatabaseHealthResponse,
            "description": "Database is unreachable or pgvector extension is missing",
        }
    },
)
def get_database_health() -> JSONResponse:
    """Check PostgreSQL connectivity and pgvector extension installation."""
    db_health = check_database_health()
    now = datetime.now(UTC)

    if db_health.connected and db_health.pgvector_enabled:
        payload = DatabaseHealthResponse(
            status="ok",
            connected=True,
            pgvector_enabled=True,
            detail="PostgreSQL connected and pgvector extension enabled.",
            timestamp=now,
        )
        return JSONResponse(status_code=status.HTTP_200_OK, content=payload.model_dump(mode="json"))

    if db_health.connected and not db_health.pgvector_enabled:
        payload = DatabaseHealthResponse(
            status="degraded",
            connected=True,
            pgvector_enabled=False,
            detail="PostgreSQL connected, but pgvector extension is not installed.",
            timestamp=now,
        )
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=payload.model_dump(mode="json"),
        )

    payload = DatabaseHealthResponse(
        status="unavailable",
        connected=False,
        pgvector_enabled=False,
        detail=db_health.error or "Unable to connect to PostgreSQL.",
        timestamp=now,
    )
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content=payload.model_dump(mode="json"),
    )
