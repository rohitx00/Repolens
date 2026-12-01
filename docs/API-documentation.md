# RepoLens — API Documentation

Base URL (local development): `http://127.0.0.1:8000`
Interactive OpenAPI docs: `/docs`

## Phase 1 Endpoints — Health

### `GET /`
Returns root service metadata and pointers to `/docs` and `/api/v1/health`.

### `GET /api/v1/health`
Application liveness check (`200 OK`).

### `GET /api/v1/health/db`
Checks PostgreSQL connectivity and whether the `pgvector` extension (`vector`) is installed (`200 OK` or `503 Service Unavailable`).

---

## Phase 2 Endpoints — Repositories (`/api/v1/repositories`)

### `POST /api/v1/repositories`
Submit a public GitHub HTTPS URL (`{"url": "https://github.com/owner/repo"}`) for ingestion.
- **Validation & Pre-flight:** Rejects non-HTTPS, non-`github.com`, IP literals, credentials, and malformed URLs (`422`), private repos (`403`), missing repos (`404`), oversized repos (`413`), and duplicate repos (`409`).
- **Response (`202 Accepted`):** Returns `RepositorySummaryResponse` with `analysis_status: "pending"` while background ingestion transitions `pending` → `cloning` → `indexing` → `ready` (or `failed`).

### `GET /api/v1/repositories`
List all registered repositories ordered by `updated_at DESC`.

### `GET /api/v1/repositories/{repo_id}`
Return `RepositoryDetailResponse` including `language_breakdown` (tracked file counts by language) and `ignored_files_count`.

### `POST /api/v1/repositories/{repo_id}/reanalyze`
Refresh GitHub metadata and enqueue a fresh shallow clone and file scan (`202 Accepted`, or `409` if already running).

### `GET /api/v1/repositories/{repo_id}/files`
List discovered files for a repository.
- Query params: `include_ignored` (bool, default `false`), `language` (string), `search` (case-insensitive substring match on `file_path`).

### `GET /api/v1/repositories/{repo_id}/files/content?path=<file_path>`
Safely read UTF-8 source content for a non-ignored tracked file.
- Enforces path-traversal protection (`400 Bad Request` on `..` or out-of-workspace paths) and rejects ignored files (`422`).

### `DELETE /api/v1/repositories/{repo_id}`
Delete the repository database record (cascading child rows) and remove its cloned workspace (`204 No Content`).

---

## Phase 3 Endpoints — Static Code Analysis & Knowledge Graph

### `POST /api/v1/repositories/{repo_id}/analyze`
Trigger or re-run Tree-sitter static analysis on an already-ingested repository (`202 Accepted`, or `409 Conflict` if busy or workspace missing).

### `GET /api/v1/repositories/{repo_id}/symbols`
List extracted code symbols (`file`, `class`, `interface`, `function`, `method`, `endpoint`) with `counts_by_type`.
- Query params: `file_path`, `symbol_type`, `search`

### `GET /api/v1/repositories/{repo_id}/symbols/{symbol_id}`
Return symbol metadata alongside incoming (`target_symbol_id == symbol_id`) and outgoing (`source_symbol_id == symbol_id`) graph relationships.

### `GET /api/v1/repositories/{repo_id}/graph`
Return the repository's initial code knowledge graph (`nodes`, `edges`, and `stats` grouped by symbol type, relationship type, and `confidence_level`).
- Query params: `relationship_type`, `confidence_level`

---

## Phase 4 Endpoints — Visualization Queries

### `GET /api/v1/repositories/{repo_id}/tree`
Return hierarchical folder → file → nested symbol tree for the **Code Explorer**.

### `GET /api/v1/repositories/{repo_id}/architecture`
Return directory/package-grouped architectural modules, inferred layer roles, language counts, and aggregated cross-module dependency edges.

### `GET /api/v1/repositories/{repo_id}/execution-flow?symbol_id=<uuid>&max_depth=5`
Trace reachable `calls` / `awaits` subgraph from a selected `endpoint`, `function`, or `method` (supporting DAGs, shared callees, multiple callers, and async edges) and return ordered `request` and `response` (`supports_return_flow`) steps.

---

## Phase 5 Endpoints — RAG Indexing & Codebase Chat

### `POST /api/v1/repositories/{repo_id}/index-rag`
Chunk tracked code/documentation files and generate local Jina Embeddings v2 Base Code vectors into PostgreSQL `pgvector` + `TSVECTOR` (`202 Accepted`).

### `GET /api/v1/repositories/{repo_id}/rag-status`
Return indexed chunk count, configured embedding model, `groq_configured` boolean, and index readiness.

### `GET /api/v1/repositories/{repo_id}/chat/sessions`
List conversation sessions for a repository.

### `POST /api/v1/repositories/{repo_id}/chat/sessions`
Create a new repository chat session (`201 Created`).

### `GET /api/v1/repositories/{repo_id}/chat/sessions/{session_id}`
Return chat session metadata and chronological message history with citations.

### `DELETE /api/v1/repositories/{repo_id}/chat/sessions/{session_id}`
Delete a chat session and all its messages (`204 No Content`).

### `POST /api/v1/repositories/{repo_id}/chat/sessions/{session_id}/messages`
Submit a natural-language question (`{"question": "..."}`), run hybrid semantic + FTS + graph retrieval and Groq grounded generation, persist messages + validated citations, and return `ChatTurnResponse` (`201 Created`).

---

## Contribution Intelligence Endpoints (Phase 6)

### `GET /api/v1/repositories/{repo_id}/contribution/overview`
Parses repository documentation (`CONTRIBUTING.md`, `README.md`, `.github` PR templates, `docs/*`) strictly read-only and returns repository-level onboarding context:
- `guideline_docs`: classified markdown/doc files with extracted headings, excerpts, and normalized paths
- `reference_commands`: test, lint, build, and setup commands extracted as non-executable display strings
- `module_responsibilities`: top-level directory groupings with dominant languages, file counts, and key symbols
- `starter_entry_points`: discovered HTTP endpoints, CLI entry points, or high-connectivity entry files
- `test_file_count` and sample `test_files`

### `POST /api/v1/repositories/{repo_id}/contribution/analyze-task`
Maps a feature, bug, or issue description (`{ "task_description": "..." }`, minimum 5 characters) to concrete codebase impact:
- Combines optional hybrid RAG context (when indexed) with deterministic keyword/symbol matching over `RepositoryFile` and `CodeSymbol`
- Traverses 1-hop `CodeRelationship` edges (`statically_confirmed` vs `inferred`) for incoming and outgoing affected dependencies
- Identifies `related_tests` via static imports/call edges and path/naming heuristics
- Synthesizes a developer brief via Groq (with Google AI Studio fallback) when configured, or falls back deterministically without requiring an external LLM key

---

## Code Quality & Refactoring Endpoints (Phase 8)

### `GET /api/v1/repositories/{repo_id}/quality/overview`
Computes deterministic, read-only maintainability metrics across persisted symbols and import/call edges:
- `quality_score` (`0-100`) and `grade` (`A`–`F`), plus `docstring_coverage_pct`
- `complexity_hotspots`: functions, methods, endpoints, and classes ranked by line span, branching tokens, and fan-out calls
- `coupling_smells`: circular file import cycles (`statically_confirmed` vs `inferred`), high fan-out hubs, and high fan-in core dependencies
- `dead_code_candidates`: non-entry functions/classes with zero static incoming references (tagged `inferred` with caveats)
- `top_recommendations`: prioritized refactoring takeaways

### `POST /api/v1/repositories/{repo_id}/quality/refactor-plan`
Generates a compatibility-safe refactoring plan for a target `symbol_id` or `file_path` (with optional `goal`):
- Inspects 1-hop incoming callers, outgoing dependencies, and source lines strictly read-only
- Synthesizes plain-text extraction steps and compatibility risk notes via Groq (with Google AI Studio fallback) when configured, or falls back deterministically
