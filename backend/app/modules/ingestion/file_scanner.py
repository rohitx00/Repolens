"""Safe repository directory scanner with language detection and ignore filtering."""

import hashlib
import os
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from app.modules.ingestion.exceptions import PathTraversalError, RepositoryTooLargeError

IGNORED_DIRS: frozenset[str] = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        "node_modules",
        "__pycache__",
        ".venv",
        "venv",
        "env",
        ".env",
        "dist",
        "build",
        "out",
        ".next",
        ".nuxt",
        ".svelte-kit",
        "target",
        "vendor",
        ".idea",
        ".vscode",
        "coverage",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        ".tox",
        ".eggs",
    }
)

IGNORED_FILENAMES: frozenset[str] = frozenset(
    {
        "package-lock.json",
        "yarn.lock",
        "pnpm-lock.yaml",
        "poetry.lock",
        "cargo.lock",
        "uv.lock",
        "composer.lock",
        "gemfile.lock",
        "pipfile.lock",
        ".ds_store",
        "thumbs.db",
    }
)

IGNORED_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".png",
        ".jpg",
        ".jpeg",
        ".gif",
        ".webp",
        ".ico",
        ".bmp",
        ".tiff",
        ".psd",
        ".pdf",
        ".zip",
        ".tar",
        ".gz",
        ".bz2",
        ".xz",
        ".7z",
        ".rar",
        ".exe",
        ".dll",
        ".so",
        ".dylib",
        ".bin",
        ".o",
        ".a",
        ".lib",
        ".pyc",
        ".pyo",
        ".class",
        ".jar",
        ".war",
        ".woff",
        ".woff2",
        ".ttf",
        ".otf",
        ".eot",
        ".mp3",
        ".mp4",
        ".wav",
        ".ogg",
        ".avi",
        ".mov",
        ".webm",
        ".sqlite",
        ".sqlite3",
        ".db",
        ".lock",
        ".map",
    }
)

EXTENSION_TO_LANGUAGE: dict[str, str] = {
    ".py": "Python",
    ".pyi": "Python",
    ".ts": "TypeScript",
    ".tsx": "TSX",
    ".js": "JavaScript",
    ".mjs": "JavaScript",
    ".cjs": "JavaScript",
    ".jsx": "JSX",
    ".go": "Go",
    ".rs": "Rust",
    ".java": "Java",
    ".kt": "Kotlin",
    ".kts": "Kotlin",
    ".cs": "C#",
    ".cpp": "C++",
    ".cc": "C++",
    ".cxx": "C++",
    ".hpp": "C++",
    ".c": "C",
    ".h": "C",
    ".rb": "Ruby",
    ".php": "PHP",
    ".swift": "Swift",
    ".scala": "Scala",
    ".sql": "SQL",
    ".html": "HTML",
    ".htm": "HTML",
    ".css": "CSS",
    ".scss": "SCSS",
    ".sass": "Sass",
    ".less": "Less",
    ".vue": "Vue",
    ".svelte": "Svelte",
    ".sh": "Shell",
    ".bash": "Shell",
    ".zsh": "Shell",
    ".ps1": "PowerShell",
    ".md": "Markdown",
    ".mdx": "Markdown",
    ".rst": "reStructuredText",
    ".json": "JSON",
    ".yaml": "YAML",
    ".yml": "YAML",
    ".toml": "TOML",
    ".xml": "XML",
    ".ini": "INI",
    ".cfg": "Config",
    ".env": "Dotenv",
    ".txt": "Text",
}

FILENAME_TO_LANGUAGE: dict[str, str] = {
    "dockerfile": "Dockerfile",
    "makefile": "Makefile",
    "cmakelists.txt": "CMake",
    "jenkinsfile": "Groovy",
    "procfile": "Procfile",
}

_NON_CODE_LANGUAGES: frozenset[str] = frozenset(
    {
        "Markdown",
        "reStructuredText",
        "JSON",
        "YAML",
        "TOML",
        "XML",
        "INI",
        "Config",
        "Dotenv",
        "Text",
    }
)


@dataclass(frozen=True)
class ScannedFileRecord:
    """Metadata extracted for a single discovered repository file."""

    file_path: str
    file_name: str
    extension: str | None
    language: str | None
    size_bytes: int
    line_count: int
    content_hash: str | None
    is_ignored: bool
    ignore_reason: str | None


@dataclass(frozen=True)
class ScanSummary:
    """Aggregate result of scanning a cloned repository."""

    files: list[ScannedFileRecord]
    tracked_file_count: int
    total_tracked_size_bytes: int
    primary_language: str | None


def detect_language(file_name: str, extension: str | None) -> str | None:
    """Identify canonical language from filename or lowercase extension."""
    lower_name = file_name.lower()
    if lower_name in FILENAME_TO_LANGUAGE:
        return FILENAME_TO_LANGUAGE[lower_name]
    if extension:
        return EXTENSION_TO_LANGUAGE.get(extension.lower())
    return None


def _contains_null_bytes(sample: bytes) -> bool:
    return b"\x00" in sample


def _count_lines(raw_bytes: bytes) -> int:
    if not raw_bytes:
        return 0
    text = raw_bytes.decode("utf-8", errors="replace")
    lines = text.splitlines()
    return len(lines) if lines else 1


def scan_repository_directory(
    repo_root: Path,
    *,
    max_file_size_kb: int,
    max_repo_size_mb: int,
    max_files_per_repo: int,
) -> ScanSummary:
    """Walk `repo_root`, filter irrelevant files, and extract language/size metadata."""
    root_resolved = repo_root.resolve()
    if not root_resolved.is_dir():
        raise FileNotFoundError(f"Repository directory does not exist: {repo_root}")

    max_file_bytes = max_file_size_kb * 1024
    max_repo_bytes = max_repo_size_mb * 1024 * 1024

    records: list[ScannedFileRecord] = []
    tracked_count = 0
    total_tracked_bytes = 0
    cumulative_walked_bytes = 0
    language_bytes: Counter[str] = Counter()

    for current_root, dir_names, file_names in os.walk(root_resolved, followlinks=False):
        current_path = Path(current_root)
        # Filter out ignored directories and symlinked directories in-place.
        kept_dirs: list[str] = []
        for dir_name in sorted(dir_names):
            dir_path = current_path / dir_name
            if dir_path.is_symlink():
                continue
            if dir_name.lower() in IGNORED_DIRS:
                continue
            kept_dirs.append(dir_name)
        dir_names[:] = kept_dirs

        for file_name in sorted(file_names):
            file_path = current_path / file_name
            if file_path.is_symlink():
                continue

            resolved_file = file_path.resolve()
            if not resolved_file.is_relative_to(root_resolved):
                raise PathTraversalError(
                    f"File path escapes repository root: {resolved_file}"
                )

            if len(records) >= max_files_per_repo:
                raise RepositoryTooLargeError(
                    f"Repository exceeds maximum file limit of {max_files_per_repo} files."
                )

            rel_path = resolved_file.relative_to(root_resolved).as_posix()
            suffix = resolved_file.suffix.lower() or None
            size_bytes = resolved_file.stat().st_size

            cumulative_walked_bytes += size_bytes
            if cumulative_walked_bytes > max_repo_bytes:
                raise RepositoryTooLargeError(
                    f"Repository content exceeds {max_repo_size_mb} MB limit."
                )

            lower_name = file_name.lower()
            ignore_reason: str | None = None

            if lower_name in IGNORED_FILENAMES:
                ignore_reason = "lock_or_system_file"
            elif lower_name.endswith(".min.js") or lower_name.endswith(".min.css"):
                ignore_reason = "minified_asset"
            elif suffix and suffix in IGNORED_EXTENSIONS:
                ignore_reason = "binary_or_asset_extension"
            elif size_bytes > max_file_bytes:
                ignore_reason = "exceeds_max_file_size"

            language = detect_language(file_name, suffix)

            if ignore_reason is not None:
                records.append(
                    ScannedFileRecord(
                        file_path=rel_path,
                        file_name=file_name,
                        extension=suffix,
                        language=language,
                        size_bytes=size_bytes,
                        line_count=0,
                        content_hash=None,
                        is_ignored=True,
                        ignore_reason=ignore_reason,
                    )
                )
                continue

            raw_bytes = resolved_file.read_bytes()
            if _contains_null_bytes(raw_bytes[:8192]):
                records.append(
                    ScannedFileRecord(
                        file_path=rel_path,
                        file_name=file_name,
                        extension=suffix,
                        language=None,
                        size_bytes=size_bytes,
                        line_count=0,
                        content_hash=None,
                        is_ignored=True,
                        ignore_reason="binary_content",
                    )
                )
                continue

            content_hash = hashlib.sha256(raw_bytes).hexdigest()
            line_count = _count_lines(raw_bytes)
            tracked_count += 1
            total_tracked_bytes += size_bytes
            if language:
                language_bytes[language] += max(size_bytes, 1)

            records.append(
                ScannedFileRecord(
                    file_path=rel_path,
                    file_name=file_name,
                    extension=suffix,
                    language=language,
                    size_bytes=size_bytes,
                    line_count=line_count,
                    content_hash=content_hash,
                    is_ignored=False,
                    ignore_reason=None,
                )
            )

    code_langs = Counter(
        {lang: weight for lang, weight in language_bytes.items() if lang not in _NON_CODE_LANGUAGES}
    )
    if code_langs:
        primary_language = code_langs.most_common(1)[0][0]
    elif language_bytes:
        primary_language = language_bytes.most_common(1)[0][0]
    else:
        primary_language = None

    return ScanSummary(
        files=records,
        tracked_file_count=tracked_count,
        total_tracked_size_bytes=total_tracked_bytes,
        primary_language=primary_language,
    )
