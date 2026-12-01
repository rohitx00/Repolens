"""GitHub REST API client for pre-flight repository metadata retrieval."""

from dataclasses import dataclass
from urllib.parse import urlparse

import httpx

from app.modules.ingestion.exceptions import (
    GitHubAPIError,
    PrivateRepositoryError,
    RepositoryNotFoundError,
    RepositoryTooLargeError,
)
from app.modules.ingestion.url_validator import ParsedGitHubRepo

GITHUB_API_BASE = "https://api.github.com"
_MAX_REDIRECTS = 2


@dataclass(frozen=True)
class GitHubRepoMetadata:
    """Normalized metadata returned by the GitHub REST API."""

    owner: str
    name: str
    full_name: str
    html_url: str
    description: str | None
    default_branch: str
    primary_language: str | None
    size_kb: int
    is_private: bool


def _is_safe_github_api_redirect(url: str) -> bool:
    parsed = urlparse(url)
    return (
        parsed.scheme.lower() == "https"
        and (parsed.hostname or "").lower() == "api.github.com"
        and parsed.port is None
    )


def fetch_github_repo_metadata(
    parsed_repo: ParsedGitHubRepo,
    *,
    max_repo_size_mb: int,
    github_token: str = "",
    timeout_seconds: float = 15.0,
    transport: httpx.BaseTransport | None = None,
) -> GitHubRepoMetadata:
    """Fetch public repository metadata from GitHub REST API with SSRF-safe redirect checks."""
    headers: dict[str, str] = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "RepoLens/0.1.0",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if github_token.strip():
        headers["Authorization"] = f"Bearer {github_token.strip()}"

    url = f"{GITHUB_API_BASE}/repos/{parsed_repo.owner}/{parsed_repo.name}"

    try:
        with httpx.Client(
            timeout=timeout_seconds,
            follow_redirects=False,
            transport=transport,
        ) as client:
            response = client.get(url, headers=headers)
            hops = 0
            while response.status_code in {301, 302, 307, 308} and hops < _MAX_REDIRECTS:
                location = response.headers.get("Location", "")
                if not location or not _is_safe_github_api_redirect(location):
                    raise GitHubAPIError("Blocked unsafe redirect from GitHub API.")
                response = client.get(location, headers=headers)
                hops += 1
    except httpx.TimeoutException as exc:
        raise GitHubAPIError("GitHub API request timed out.") from exc
    except httpx.HTTPError as exc:
        raise GitHubAPIError(f"Failed to contact GitHub API: {exc}") from exc

    if response.status_code == 404:
        raise RepositoryNotFoundError(
            f"GitHub repository '{parsed_repo.full_name}' was not found or is private."
        )
    if response.status_code in {401, 403, 429}:
        raise GitHubAPIError(
            f"GitHub API denied or rate-limited request (HTTP {response.status_code})."
        )
    if response.status_code >= 400:
        raise GitHubAPIError(f"GitHub API returned unexpected HTTP {response.status_code}.")

    try:
        payload = response.json()
    except ValueError as exc:
        raise GitHubAPIError("GitHub API returned invalid JSON.") from exc

    is_private = bool(payload.get("private", False))
    if is_private:
        raise PrivateRepositoryError("Only public GitHub repositories are supported.")

    size_kb = int(payload.get("size") or 0)
    max_kb = max_repo_size_mb * 1024
    if size_kb > max_kb:
        raise RepositoryTooLargeError(
            f"Repository size ({size_kb / 1024:.1f} MB) exceeds limit of {max_repo_size_mb} MB."
        )

    owner_data = payload.get("owner") or {}
    owner_login = str(owner_data.get("login") or parsed_repo.owner)
    repo_name = str(payload.get("name") or parsed_repo.name)
    full_name = str(payload.get("full_name") or f"{owner_login}/{repo_name}")
    default_branch = str(payload.get("default_branch") or "main")

    return GitHubRepoMetadata(
        owner=owner_login,
        name=repo_name,
        full_name=full_name,
        html_url=f"https://github.com/{full_name}",
        description=payload.get("description"),
        default_branch=default_branch,
        primary_language=payload.get("language"),
        size_kb=size_kb,
        is_private=False,
    )
