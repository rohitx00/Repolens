# RepoLens — Software Requirements Specification (SRS)

## 1. Purpose

RepoLens helps developers understand unfamiliar GitHub repositories through static code analysis, interactive architecture and execution-flow visualizations, and evidence-backed AI codebase chat.

## 2. Functional Requirements

| ID | Category | Requirement | Target Phase |
| --- | --- | --- | --- |
| FR-01 | Foundation | Provide REST health and DB/`pgvector` readiness endpoints. | Phase 1 (Done) |
| FR-02 | Ingestion | Validate public GitHub URLs, fetch metadata/files, track commit SHA and status. | Phase 2 |
| FR-03 | Ingestion | Filter binary, vendor, lock, and oversized files under resource caps. | Phase 2 |
| FR-04 | Analysis | Parse supported languages via Tree-sitter to extract symbols and imports/calls. | Phase 3 |
| FR-05 | Analysis | Distinguish `statically_confirmed` vs `inferred` relationships in a graph model. | Phase 3 |
| FR-06 | Visualization | Interactive repository tree, architecture view, dependency graph, and code viewer. | Phase 4 |
| FR-07 | Visualization | Tree-based execution flow with blue outgoing request and green return animations. | Phase 4 |
| FR-08 | AI Chat | Hybrid retrieval (`pgvector` + PostgreSQL FTS + code graph) + Groq grounded answers. | Phase 5 |
| FR-09 | AI Chat | Provide verifiable file-path and line-number citations with conversation history. | Phase 5 |
| FR-10 | Contribution | Analyze contribution docs and map tasks to affected files, dependencies, and tests. | Phase 6 |

## 3. Non-Functional Requirements

- **Security:** Prevent SSRF, path traversal, prompt injection leakage, and arbitrary code execution.
- **Reliability:** Enforce file-size (`MAX_FILE_SIZE_KB`), repo-size (`MAX_REPO_SIZE_MB`), file-count (`MAX_FILES_PER_REPO`), and timeout (`ANALYSIS_TIMEOUT_SECONDS`) caps.
- **Maintainability:** Modular Python backend with Pydantic v2 validation and typed TypeScript React frontend.
- **Grounding:** Never fabricate symbols, relationships, file paths, or line ranges.
