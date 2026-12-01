"""Domain exceptions for GitHub repository ingestion."""


class IngestionError(Exception):
    """Base error for repository ingestion failures."""


class InvalidGitHubUrlError(IngestionError):
    """Raised when a submitted URL is not a valid public GitHub repository URL."""


class RepositoryNotFoundError(IngestionError):
    """Raised when the target GitHub repository does not exist."""


class PrivateRepositoryError(IngestionError):
    """Raised when the target GitHub repository is private or inaccessible."""


class RepositoryTooLargeError(IngestionError):
    """Raised when a repository exceeds configured size or file-count limits."""


class GitHubAPIError(IngestionError):
    """Raised when GitHub REST API requests fail or rate-limit."""


class GitCloneError(IngestionError):
    """Raised when safe shallow cloning fails or times out."""


class PathTraversalError(IngestionError):
    """Raised when a file path attempts to escape the repository root."""


class AnalysisTimeoutError(IngestionError):
    """Raised when repository ingestion or static analysis exceeds the configured time budget."""
