"""Tree-sitter language and parser registry."""

from functools import lru_cache

import tree_sitter_javascript as ts_javascript
import tree_sitter_python as ts_python
import tree_sitter_typescript as ts_typescript
from tree_sitter import Language, Parser

SUPPORTED_LANGUAGES: frozenset[str] = frozenset(
    {"Python", "JavaScript", "JSX", "TypeScript", "TSX"}
)


@lru_cache(maxsize=8)
def get_tree_sitter_language(language_name: str) -> Language:
    """Return a cached Tree-sitter Language instance for a supported language."""
    if language_name == "Python":
        return Language(ts_python.language())
    if language_name in {"JavaScript", "JSX"}:
        return Language(ts_javascript.language())
    if language_name == "TypeScript":
        return Language(ts_typescript.language_typescript())
    if language_name == "TSX":
        return Language(ts_typescript.language_tsx())
    raise ValueError(f"Unsupported Tree-sitter language: {language_name}")


def create_parser(language_name: str) -> Parser:
    """Create a configured Tree-sitter Parser for the requested language."""
    lang = get_tree_sitter_language(language_name)
    return Parser(lang)
