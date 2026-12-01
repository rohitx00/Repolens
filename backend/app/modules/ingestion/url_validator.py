"""Strict GitHub repository URL validation and SSRF defense."""

import ipaddress
import re
from dataclasses import dataclass
from urllib.parse import urlparse

from app.modules.ingestion.exceptions import InvalidGitHubUrlError

_OWNER_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$")
_REPO_RE = re.compile(r"^[A-Za-z0-9._-]+$")


@dataclass(frozen=True)
class ParsedGitHubRepo:
    """Validated and canonicalized GitHub repository reference."""

    owner: str
    name: str
    full_name: str
    canonical_url: str


def _is_ip_literal(host: str) -> bool:
    try:
        ipaddress.ip_address(host.strip("[]"))
        return True
    except ValueError:
        return False


def validate_github_repo_url(raw_url: str) -> ParsedGitHubRepo:
    """Validate that `raw_url` is a canonical public HTTPS GitHub repository URL.

    Rejects non-HTTPS schemes, credentials in URL, custom ports, query parameters,
    fragments, IP literals, non-github.com hosts, and path-traversal segments.
    """
    candidate = raw_url.strip()
    if not candidate:
        raise InvalidGitHubUrlError("Repository URL cannot be empty.")

    if any(ch.isspace() for ch in candidate):
        raise InvalidGitHubUrlError("Repository URL must not contain whitespace.")

    parsed = urlparse(candidate)

    if parsed.scheme.lower() != "https":
        raise InvalidGitHubUrlError("Only HTTPS GitHub repository URLs are supported.")

    if parsed.username or parsed.password:
        raise InvalidGitHubUrlError("Repository URL must not contain embedded credentials.")

    if parsed.port is not None:
        raise InvalidGitHubUrlError("Repository URL must not specify a custom port.")

    hostname = (parsed.hostname or "").lower()
    if not hostname or _is_ip_literal(hostname) or hostname != "github.com":
        raise InvalidGitHubUrlError("Only https://github.com/<owner>/<repo> URLs are allowed.")

    if parsed.query or parsed.fragment:
        raise InvalidGitHubUrlError(
            "Repository URL must not contain query parameters or fragments."
        )

    segments = [segment for segment in parsed.path.split("/") if segment]
    if len(segments) != 2:
        raise InvalidGitHubUrlError(
            "URL path must match https://github.com/<owner>/<repo>."
        )

    owner, repo_name = segments
    if repo_name.endswith(".git"):
        repo_name = repo_name[:-4]

    if not _OWNER_RE.fullmatch(owner):
        raise InvalidGitHubUrlError(f"Invalid GitHub owner name: '{owner}'.")

    if repo_name in {".", ".."} or not _REPO_RE.fullmatch(repo_name):
        raise InvalidGitHubUrlError(f"Invalid GitHub repository name: '{repo_name}'.")

    full_name = f"{owner}/{repo_name}"
    canonical_url = f"https://github.com/{full_name}"
    return ParsedGitHubRepo(
        owner=owner,
        name=repo_name,
        full_name=full_name,
        canonical_url=canonical_url,
    )
