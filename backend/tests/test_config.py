"""Tests for typed application configuration."""

import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_default_settings_load() -> None:
    """Default settings provide safe values and parsed CORS origins."""
    settings = Settings(_env_file=None)
    assert settings.app_name == "RepoLens"
    assert settings.api_v1_prefix == "/api/v1"
    assert settings.cors_origins_list == [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]
    assert settings.max_repo_size_mb == 200
    assert settings.max_file_size_kb == 512


def test_invalid_log_level_rejected() -> None:
    """Invalid log levels fail validation."""
    with pytest.raises(ValidationError):
        Settings(_env_file=None, log_level="TRACE")
