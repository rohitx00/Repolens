"""Tests for root and v1 health endpoints."""

from fastapi.testclient import TestClient

from app.api.v1 import health as health_module
from app.core.database import DatabaseHealth


def test_root_endpoint(client: TestClient) -> None:
    """Root endpoint exposes service metadata and health pointer."""
    response = client.get("/")
    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "RepoLens"
    assert body["health"] == "/api/v1/health"


def test_liveness_endpoint(client: TestClient) -> None:
    """Liveness endpoint returns 200 and expected fields."""
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["app_name"] == "RepoLens"
    assert "timestamp" in body


def test_db_health_ok(client: TestClient, monkeypatch) -> None:
    """Database health returns 200 when connected and pgvector is enabled."""
    monkeypatch.setattr(
        health_module,
        "check_database_health",
        lambda: DatabaseHealth(connected=True, pgvector_enabled=True),
    )
    response = client.get("/api/v1/health/db")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["connected"] is True
    assert body["pgvector_enabled"] is True


def test_db_health_degraded_without_pgvector(client: TestClient, monkeypatch) -> None:
    """Database health returns 503 degraded when pgvector extension is missing."""
    monkeypatch.setattr(
        health_module,
        "check_database_health",
        lambda: DatabaseHealth(connected=True, pgvector_enabled=False),
    )
    response = client.get("/api/v1/health/db")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "degraded"
    assert body["connected"] is True
    assert body["pgvector_enabled"] is False


def test_db_health_unavailable(client: TestClient, monkeypatch) -> None:
    """Database health returns 503 unavailable when PostgreSQL is unreachable."""
    monkeypatch.setattr(
        health_module,
        "check_database_health",
        lambda: DatabaseHealth(connected=False, pgvector_enabled=False, error="connection refused"),
    )
    response = client.get("/api/v1/health/db")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "unavailable"
    assert body["connected"] is False
    assert "connection refused" in body["detail"]
