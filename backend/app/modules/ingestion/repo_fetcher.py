"""Safe shallow Git repository cloning with hooks, symlinks, and secrets disabled."""

import os
import shutil
import stat
import subprocess
from dataclasses import dataclass
from pathlib import Path

from app.modules.ingestion.exceptions import GitCloneError


@dataclass(frozen=True)
class ClonedRepository:
    """Result of cloning a repository snapshot into an isolated workspace."""

    work_dir: Path
    commit_sha: str


def _handle_remove_readonly(func, path: str, _exc_info) -> None:
    """Clear read-only attributes (e.g., Windows .git pack files) during directory cleanup."""
    os.chmod(path, stat.S_IWRITE)
    func(path)


def safe_remove_directory(target_dir: Path) -> None:
    """Remove a directory tree cleanly, handling Windows read-only files."""
    if not target_dir.exists():
        return
    shutil.rmtree(target_dir, onexc=_handle_remove_readonly)


def _sanitized_git_env() -> dict[str, str]:
    """Build a minimal environment for git subprocesses with no application secrets."""
    allowed_keys = ("PATH", "SYSTEMROOT", "WINDIR", "COMSPEC", "TEMP", "TMP", "HOME")
    env = {key: os.environ[key] for key in allowed_keys if key in os.environ}
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GIT_ALLOW_PROTOCOL"] = "https"
    return env


def clone_public_repository(
    canonical_url: str,
    branch: str,
    target_dir: Path,
    *,
    timeout_seconds: int = 300,
) -> ClonedRepository:
    """Perform a shallow, single-branch git clone without executing hooks or symlinks."""
    if not canonical_url.startswith("https://github.com/"):
        raise GitCloneError("Refusing to clone non-GitHub HTTPS URL.")

    safe_remove_directory(target_dir)
    target_dir.parent.mkdir(parents=True, exist_ok=True)

    hooks_null = "NUL" if os.name == "nt" else "/dev/null"
    env = _sanitized_git_env()

    clone_cmd = [
        "git",
        "-c",
        "core.symlinks=false",
        "-c",
        f"core.hooksPath={hooks_null}",
        "-c",
        "submodule.recurse=false",
        "-c",
        "init.templateDir=",
        "clone",
        "--depth",
        "1",
        "--single-branch",
        "--branch",
        branch,
        canonical_url,
        str(target_dir),
    ]

    try:
        result = subprocess.run(
            clone_cmd,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            env=env,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        safe_remove_directory(target_dir)
        raise GitCloneError(f"Repository clone timed out after {timeout_seconds}s.") from exc
    except OSError as exc:
        safe_remove_directory(target_dir)
        raise GitCloneError(f"Failed to invoke git executable: {exc}") from exc

    if result.returncode != 0:
        safe_remove_directory(target_dir)
        stderr = (result.stderr or "").strip()
        raise GitCloneError(f"Git clone failed: {stderr or 'unknown error'}")

    rev_parse_cmd = ["git", "-C", str(target_dir), "rev-parse", "HEAD"]
    try:
        rev_result = subprocess.run(
            rev_parse_cmd,
            capture_output=True,
            text=True,
            timeout=15,
            env=env,
            check=False,
        )
    except (subprocess.TimeoutExpired, OSError) as exc:
        safe_remove_directory(target_dir)
        raise GitCloneError(f"Failed to determine cloned commit SHA: {exc}") from exc

    if rev_result.returncode != 0 or not rev_result.stdout.strip():
        safe_remove_directory(target_dir)
        raise GitCloneError("Could not resolve HEAD commit SHA after clone.")

    commit_sha = rev_result.stdout.strip()

    # Remove .git metadata directory after recording HEAD SHA to keep workspace clean and minimal.
    safe_remove_directory(target_dir / ".git")

    return ClonedRepository(work_dir=target_dir, commit_sha=commit_sha)
