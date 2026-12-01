"""Tests for repository directory scanning, language detection, and ignore rules."""

from pathlib import Path

import pytest

from app.modules.ingestion.exceptions import RepositoryTooLargeError
from app.modules.ingestion.file_scanner import scan_repository_directory


def test_scanner_filters_irrelevant_and_detects_languages(tmp_path: Path) -> None:
    """Ignored dirs, lockfiles, binaries, and oversized files are filtered accurately."""
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "main.py").write_text(
        "def hello():\n    return 'world'\n", encoding="utf-8"
    )
    (tmp_path / "src" / "app.ts").write_text("export const x = 1;\n", encoding="utf-8")
    (tmp_path / "README.md").write_text("# Demo\n\nLonger documentation text.\n", encoding="utf-8")
    (tmp_path / "package-lock.json").write_text('{"lockfileVersion": 3}', encoding="utf-8")
    (tmp_path / "logo.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    (tmp_path / "binary.dat").write_bytes(b"abc\x00def")
    (tmp_path / "huge.py").write_text("x = 1\n" * 500, encoding="utf-8")

    # Ignored directories should not be descended into.
    (tmp_path / "node_modules" / "pkg").mkdir(parents=True)
    (tmp_path / "node_modules" / "pkg" / "index.js").write_text(
        "module.exports = {};", encoding="utf-8"
    )
    (tmp_path / "__pycache__").mkdir()
    (tmp_path / "__pycache__" / "main.cpython-312.pyc").write_bytes(b"\x00\x00")

    summary = scan_repository_directory(
        tmp_path,
        max_file_size_kb=1,
        max_repo_size_mb=10,
        max_files_per_repo=100,
    )

    by_path = {item.file_path: item for item in summary.files}

    assert "node_modules/pkg/index.js" not in by_path
    assert "__pycache__/main.cpython-312.pyc" not in by_path

    assert by_path["src/main.py"].is_ignored is False
    assert by_path["src/main.py"].language == "Python"
    assert by_path["src/main.py"].line_count == 2
    assert by_path["src/main.py"].content_hash is not None

    assert by_path["src/app.ts"].language == "TypeScript"
    assert by_path["README.md"].language == "Markdown"

    assert by_path["package-lock.json"].is_ignored is True
    assert by_path["package-lock.json"].ignore_reason == "lock_or_system_file"

    assert by_path["logo.png"].is_ignored is True
    assert by_path["logo.png"].ignore_reason == "binary_or_asset_extension"

    assert by_path["binary.dat"].is_ignored is True
    assert by_path["binary.dat"].ignore_reason == "binary_content"

    assert by_path["huge.py"].is_ignored is True
    assert by_path["huge.py"].ignore_reason == "exceeds_max_file_size"

    assert summary.tracked_file_count == 3
    assert summary.primary_language == "Python"


def test_scanner_enforces_max_files_limit(tmp_path: Path) -> None:
    """Scanner aborts cleanly when file count exceeds max_files_per_repo."""
    for idx in range(5):
        (tmp_path / f"f{idx}.py").write_text("pass\n", encoding="utf-8")

    with pytest.raises(RepositoryTooLargeError):
        scan_repository_directory(
            tmp_path,
            max_file_size_kb=64,
            max_repo_size_mb=10,
            max_files_per_repo=3,
        )
