"""Shared pytest fixtures for RepoLens backend tests."""

from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client() -> Generator[TestClient, None, None]:
    """Return a FastAPI TestClient wired to the application."""
    with TestClient(app) as test_client:
        yield test_client
