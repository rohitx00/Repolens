"""Tests for strict GitHub repository URL validation and SSRF defenses."""

import pytest

from app.modules.ingestion.exceptions import InvalidGitHubUrlError
from app.modules.ingestion.url_validator import validate_github_repo_url


@pytest.mark.parametrize(
    ("raw_url", "expected_full_name"),
    [
        ("https://github.com/fastapi/fastapi", "fastapi/fastapi"),
        ("https://github.com/fastapi/fastapi/", "fastapi/fastapi"),
        ("https://github.com/fastapi/fastapi.git", "fastapi/fastapi"),
        ("  https://GITHUB.COM/pallets/flask.git  ", "pallets/flask"),
        ("https://github.com/org-1/repo.name_2", "org-1/repo.name_2"),
    ],
)
def test_valid_github_urls_normalized(raw_url: str, expected_full_name: str) -> None:
    """Valid public GitHub HTTPS URLs parse into canonical owner/name references."""
    parsed = validate_github_repo_url(raw_url)
    assert parsed.full_name == expected_full_name
    assert parsed.canonical_url == f"https://github.com/{expected_full_name}"


@pytest.mark.parametrize(
    "bad_url",
    [
        "",
        "   ",
        "http://github.com/fastapi/fastapi",
        "ssh://git@github.com/fastapi/fastapi.git",
        "file:///etc/passwd",
        "git://github.com/fastapi/fastapi.git",
        "https://gitlab.com/fastapi/fastapi",
        "https://127.0.0.1/fastapi/fastapi",
        "https://169.254.169.254/latest/meta-data",
        "https://user:pass@github.com/fastapi/fastapi",
        "https://github.com:8443/fastapi/fastapi",
        "https://github.com/fastapi/fastapi?tab=readme",
        "https://github.com/fastapi/fastapi#readme",
        "https://github.com/fastapi",
        "https://github.com/fastapi/fastapi/tree/main",
        "https://github.com/fastapi/..",
        "https://github.com/-invalid/repo",
        "https://github.com/fastapi/repo with space",
    ],
)
def test_invalid_or_ssrf_urls_rejected(bad_url: str) -> None:
    """Non-HTTPS, non-GitHub, IP-literal, credentialed, and malformed URLs are rejected."""
    with pytest.raises(InvalidGitHubUrlError):
        validate_github_repo_url(bad_url)
