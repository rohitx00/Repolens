"""Tests for GitHub REST API pre-flight metadata retrieval."""

import json

import httpx
import pytest

from app.modules.ingestion.exceptions import (
    GitHubAPIError,
    PrivateRepositoryError,
    RepositoryNotFoundError,
    RepositoryTooLargeError,
)
from app.modules.ingestion.github_client import fetch_github_repo_metadata
from app.modules.ingestion.url_validator import validate_github_repo_url


def test_fetch_public_repo_metadata_success() -> None:
    """Public repository metadata is normalized accurately."""
    parsed = validate_github_repo_url("https://github.com/octocat/hello-world")

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "name": "hello-world",
                "full_name": "octocat/hello-world",
                "owner": {"login": "octocat"},
                "description": "Sample repo",
                "default_branch": "main",
                "language": "Python",
                "size": 1024,
                "private": False,
            },
        )

    meta = fetch_github_repo_metadata(
        parsed,
        max_repo_size_mb=50,
        transport=httpx.MockTransport(handler),
    )
    assert meta.full_name == "octocat/hello-world"
    assert meta.default_branch == "main"
    assert meta.primary_language == "Python"
    assert meta.size_kb == 1024


def test_fetch_private_repo_rejected() -> None:
    """Private repositories are rejected."""
    parsed = validate_github_repo_url("https://github.com/octocat/secret")

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"private": True, "size": 10})

    with pytest.raises(PrivateRepositoryError):
        fetch_github_repo_metadata(
            parsed,
            max_repo_size_mb=50,
            transport=httpx.MockTransport(handler),
        )


def test_fetch_oversized_repo_rejected() -> None:
    """Repositories exceeding max_repo_size_mb are rejected before cloning."""
    parsed = validate_github_repo_url("https://github.com/octocat/huge")

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"private": False, "size": 300 * 1024})

    with pytest.raises(RepositoryTooLargeError):
        fetch_github_repo_metadata(
            parsed,
            max_repo_size_mb=200,
            transport=httpx.MockTransport(handler),
        )


def test_fetch_not_found_raises() -> None:
    """404 responses raise RepositoryNotFoundError."""
    parsed = validate_github_repo_url("https://github.com/octocat/missing")

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, content=json.dumps({"message": "Not Found"}))

    with pytest.raises(RepositoryNotFoundError):
        fetch_github_repo_metadata(
            parsed,
            max_repo_size_mb=50,
            transport=httpx.MockTransport(handler),
        )


def test_unsafe_redirect_blocked() -> None:
    """Redirects pointing outside api.github.com are blocked."""
    parsed = validate_github_repo_url("https://github.com/octocat/redirected")

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"Location": "http://127.0.0.1/internal"})

    with pytest.raises(GitHubAPIError):
        fetch_github_repo_metadata(
            parsed,
            max_repo_size_mb=50,
            transport=httpx.MockTransport(handler),
        )
