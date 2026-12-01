# RepoLens — Implementation Log

## Phase 1 — Project Foundation and System Design (2026-11-30)

### Decisions Made
- Selected a **modular monolithic** FastAPI architecture (`backend/app/`) paired with a React + Vite + Tailwind CSS + shadcn/ui dark-first frontend (`frontend/`).
- Configured `docker-compose.yml` using `pgvector/pgvector:pg16` for reproducible PostgreSQL 16 + `pgvector` support on Windows, while keeping `DATABASE_URL` configurable for any PostgreSQL instance.
- Established all 7 foundational tables in SQLAlchemy 2.0 ORM and Alembic revision `0001_initial_schema`:
  - `repositories`, `repository_files`, `code_symbols`, `code_relationships`, `code_chunks`, `chat_sessions`, `chat_messages`.
- Modeled `code_relationships` as a general directed graph with `confidence_level` (`statically_confirmed` | `inferred`) and `is_async` rather than assuming strict trees.
- Sized `code_chunks.embedding` to `VECTOR(768)` for Jina Embeddings v2 Base Code and added a GIN-indexed `TSVECTOR` column for PostgreSQL Full-Text Search.

### Verification Summary
- **Backend tests (`backend/.venv/Scripts/pytest.exe -v backend/tests`):** 12 passed (config validation, `/`, `/api/v1/health`, `/api/v1/health/db` mocked states, ORM metadata, PostgreSQL DDL compilation, and Alembic offline upgrade SQL generation).
- **Backend lint (`backend/.venv/Scripts/ruff.exe check backend`):** Passed with 0 errors.
- **Frontend build (`npm run build --prefix frontend`):** `tsc -b && vite build` passed cleanly (1588 modules transformed, production bundle emitted to `frontend/dist/`).
- **Live PostgreSQL + `pgvector` & Alembic:** Started `repolens-postgres` (`pgvector/pgvector:pg16`), applied `0001_initial_schema` via `alembic upgrade head`, and verified `GET /api/v1/health/db` returns `{"status":"ok","connected":true,"pgvector_enabled":true}`.

---

## Phase 2 — GitHub Repository Ingestion (2026-11-30)

### Decisions Made
- Added strict GitHub HTTPS URL & SSRF validation (`url_validator.py`) rejecting non-HTTPS schemes, IP literals, embedded credentials, custom ports, and query/fragment strings.
- Added pre-flight GitHub REST API metadata check (`github_client.py`) enforcing public-repo-only access, `MAX_REPO_SIZE_MB` limit, and `api.github.com`-only redirect checks.
- Implemented safe shallow `git clone` (`repo_fetcher.py`) with `core.symlinks=false`, `core.hooksPath` disabled, `submodule.recurse=false`, `init.templateDir=`, and a secret-stripped subprocess environment; removes `.git` after recording `HEAD` commit SHA.
- Implemented safe directory walking & language/ignore scanner (`file_scanner.py`) skipping symlinks and build/vendor dirs, flagging lockfiles/binaries/minified/oversized files, computing SHA-256 hashes and line counts, and preventing path traversal.
- Added `/api/v1/repositories` endpoints and a React Repositories management + line-numbered file preview workspace.

### Verification Summary
- **Backend tests (`backend/.venv/Scripts/pytest.exe -v backend/tests`):** 44 passed, 0 failed (Phase 1 suite + URL/SSRF validation, mocked GitHub API pre-flight, directory scanner & ignore/limit rules, and `/api/v1/repositories` lifecycle + path-traversal integration tests).
- **Backend lint (`backend/.venv/Scripts/ruff.exe check backend`):** All checks passed (0 errors).
- **Frontend build (`npm run build --prefix frontend`):** `tsc -b && vite build` passed cleanly (1590 modules transformed in 5.15s).
- **Live PostgreSQL + FastAPI verification:** Confirmed `GET /api/v1/health/db` returns `{"status":"ok","connected":true,"pgvector_enabled":true}` and `GET /api/v1/repositories` returns `{"items":[],"total":0}` against the live `repolens-postgres` container.

---

## Phase 3 — Static Code Analysis (2026-11-30)

### Decisions Made
- Integrated `tree-sitter` with prebuilt grammars (`tree-sitter-python`, `tree-sitter-javascript`, `tree-sitter-typescript`) via `parser_registry.py` covering Python, JavaScript, JSX, TypeScript, and TSX.
- Implemented Python (`python_extractor.py`) and JS/TS (`js_ts_extractor.py`) AST extractors capturing `file`, `class`, `interface`, `function`, `method`, and route-decorated `endpoint` symbols with exact line ranges, signatures, docstrings, async flags, imports, inheritance, and call sites.
- Built `graph_builder.py` to resolve local/relative/alias imports, `self`/`cls`/`this` calls, imported calls, and unambiguous unique cross-file calls, strictly labeling `statically_confirmed` vs `inferred` and never fabricating targets for builtins or missing symbols.
- Hooked static analysis into `run_ingestion_pipeline` (`cloning` -> `indexing` -> `parsing` -> `ready`) and exposed `/analyze`, `/symbols`, `/symbols/{symbol_id}`, and `/graph` endpoints plus a frontend **Symbols & Graph** inspector.

### Verification Summary
- **Backend tests (`backend/.venv/Scripts/pytest.exe -v backend/tests`):** 48 passed, 0 failed (covers Phase 1 + Phase 2 + Tree-sitter Python & JS/TS/TSX extractors, multi-caller/async/confidence knowledge graph resolution, and `/analyze`, `/symbols`, `/symbols/{id}`, `/graph` API endpoints).
- **Backend lint (`backend/.venv/Scripts/ruff.exe check backend`):** All checks passed (0 errors; configured `exclude = ["data", ".venv"]` in `pyproject.toml`).
- **Frontend build (`npm run build --prefix frontend`):** `tsc -b && vite build` passed cleanly (1590 modules transformed in 4.63s).

---

## Phase 4 — Interactive Codebase Visualization (2026-11-30)

### Decisions Made
- Installed `@xyflow/react` and created dark-first React Flow styles plus directional SVG dash animations (`repolens-edge-request` in blue, `repolens-edge-response` in green).
- Built `visualization_service.py` exposing `/tree`, `/architecture`, and `/execution-flow` endpoints:
  - `/execution-flow` supports real DAGs, shared callees (`is_shared_callee`), multiple callers (`incoming_callers`), cycle protection, and explicit `supports_return_flow` flags so `await`/async edges do not falsely emit synchronous return steps.
- Built **Code Explorer**, **Architecture**, **Dependency Graph**, and **Execution Flow** views in React, synchronized through a shared header repository switcher and direct node-to-source line-range navigation.

### Verification Summary
- **Backend tests (`backend/.venv/Scripts/pytest.exe -v backend/tests`):** 49 passed, 0 failed (includes Phase 1–3 tests plus `/tree`, `/architecture`, and `/execution-flow` multi-caller, shared-callee, and async vs sync return tests).
- **Backend lint (`backend/.venv/Scripts/ruff.exe check backend`):** All checks passed (0 errors).
- **Frontend build (`npm run build --prefix frontend`):** `tsc -b && vite build` passed cleanly (1615 modules transformed in 8.43s with `@xyflow/react`).

---

## Phase 5 — RAG-Based Codebase Chat (2026-12-01)

### Decisions Made
- Implemented code-aware chunking (`chunker.py`) aligned to Phase 3 AST symbols (`class`, `interface`, `function`, `method`, `endpoint`) with overlapping sliding-window fallback for large functions, config files, and Markdown docs.
- Added local Jina Embeddings v2 Base Code (`embedder.py`, 768 dims) and PostgreSQL `pgvector` + `to_tsvector('simple', ...)` indexing (`indexer.py`).
- Built hybrid retrieval (`retriever.py`) fusing `pgvector` cosine distance, PostgreSQL FTS rank via Reciprocal Rank Fusion (RRF), and `CodeRelationship` neighbor expansion.
- Built prompt-injection-resistant Groq generation (`generator.py`) wrapping evidence in `<repository_evidence>` tags, enforcing `statically_confirmed` vs `inferred` honesty, and validating every emitted citation against retrieved files.
- Added persistent `chat_sessions` / `chat_messages` APIs (`api/v1/chat.py`) and the **Codebase Chat** view (`CodebaseChatView.tsx`) with click-to-Code-Explorer citations.

### Verification Summary
- **Backend tests (`backend/.venv/Scripts/pytest.exe -v backend/tests`):** 53 passed, 0 failed (includes Phase 1–4 tests plus code-aware chunking, hybrid semantic/keyword/graph retrieval, citation validation, prompt-injection delimiter tests, and `/index-rag`, `/rag-status`, `/chat/sessions`, `/messages` endpoints).
- **Backend lint (`backend/.venv/Scripts/ruff.exe check backend`):** All checks passed (0 errors).
- **Frontend build (`npm run build --prefix frontend`):** `tsc -b && vite build` passed cleanly (1616 modules transformed in 10.86s).

### Post-Phase-5 Updates
- Pinned `transformers>=4.41.0,<5.0.0` (`4.57.6`) in `pyproject.toml` so `jinaai/jina-embeddings-v2-base-code` loads without `transformers 5.x` breaking `find_pruneable_heads_and_indices`.
- Updated default `GROQ_MODEL` to `openai/gpt-oss-120b` with automatic account model discovery on `model_not_found`.
- Added Google AI Studio (`gemini-2.5-flash` default) secondary LLM fallback via `httpx` (`GEMINI_API_KEY`, `GEMINI_FALLBACK_MODEL`) when Groq is unconfigured or fails.
- Bounded Jina CPU memory during embedding (`max_seq_length=512`, `embedding_batch_size=4`, `torch.inference_mode()`, and `MAX_CHUNK_CHARS=2000` sub-splitting in `chunker.py`) to prevent `DefaultCPUAllocator` OOM on long/dense files.

---

## Phase 6 — Contribution Intelligence

### Summary
Implemented read-only contribution onboarding analysis and feature/bug impact mapping across backend and frontend, synchronized with Code Explorer and Execution Flow.

### Files Created
- `backend/app/modules/contribution/__init__.py`
- `backend/app/modules/contribution/guidelines_analyzer.py`
- `backend/app/modules/contribution/impact_analyzer.py`
- `backend/app/schemas/contribution.py`
- `backend/app/api/v1/contribution.py`
- `backend/tests/test_contribution_api.py`
- `frontend/src/components/contribution/ContributionInsightsView.tsx`

### Files Updated
- `backend/app/api/v1/router.py`
- `frontend/src/lib/api.ts`
- `frontend/src/components/layout/AppShell.tsx`
- `frontend/src/App.tsx`
- `README.md`, `docs/architecture.md`, `docs/API-documentation.md`, `docs/development-roadmap.md`, `docs/implementation-log.md`

### Verification Results
- `backend\.venv\Scripts\pytest.exe -v backend\tests`: `56 passed`
- `backend\.venv\Scripts\ruff.exe check backend`: `All checks passed!`
- `npm run build --prefix frontend`: `tsc -b && vite build` succeeded (`1617` modules transformed)

---

## Phase 7 — Security, Testing and Deployment

### Summary
Completed security hardening, automated security & resource-limit stress tests, reproducible offline RAG retrieval & grounding evaluation, Vite bundle chunking, Docker container packaging, and CI verification.

### Files Created
- `backend/app/modules/rag/evaluator.py`
- `backend/tests/test_security_audit.py`
- `backend/tests/test_resource_limits.py`
- `backend/tests/test_rag_evaluation.py`
- `backend/Dockerfile`, `backend/.dockerignore`, `backend/docker-entrypoint.sh`
- `frontend/Dockerfile`, `frontend/.dockerignore`, `frontend/nginx.conf`
- `.github/workflows/ci.yml`

### Files Updated
- `backend/app/main.py` (HTTP security headers middleware)
- `backend/app/modules/ingestion/exceptions.py` (`AnalysisTimeoutError`)
- `backend/app/modules/ingestion/service.py` (error sanitization, symlink rejection, pipeline timeout budget)
- `backend/app/modules/analysis/service.py` (`deadline` enforcement, symlink rejection)
- `backend/app/modules/analysis/visualization_service.py` (step cap on dense/cyclic execution flows)
- `backend/app/modules/rag/indexer.py` and `backend/app/modules/contribution/guidelines_analyzer.py` (symlink rejection)
- `frontend/vite.config.ts` (`manualChunks` for `flow-vendor` and `icons-vendor`)
- `docker-compose.yml` (`full` profile with `backend` + `frontend` + `postgres` and resource limits)
- `.env.example`, `README.md`, `docs/architecture.md`, `docs/security.md`, `docs/development-roadmap.md`, `docs/implementation-log.md`

### Verification Results
- `backend\.venv\Scripts\pytest.exe -v backend\tests`: `78 passed` (0 failed, 0 skipped)
- `backend\.venv\Scripts\ruff.exe check backend`: `All checks passed!`
- `npm run build --prefix frontend`: `tsc -b && vite build` succeeded with `1617` modules and zero chunk-size warnings
- `docker compose --profile full config -q`: exited `0`

---

## Phase 8 — Code Quality & Refactoring Advisor

### Summary
Added deterministic static maintainability analysis (health scoring, complexity hotspots, circular import/coupling smells, and inferred dead-code candidates), interactive compatibility-safe refactoring plans with clean plain-text output, and a dedicated Quality & Refactor workspace UI.

### Files Created
- `backend/app/modules/quality/__init__.py`
- `backend/app/modules/quality/analyzer.py`
- `backend/app/modules/quality/advisor.py`
- `backend/app/schemas/quality.py`
- `backend/app/api/v1/quality.py`
- `backend/tests/test_quality_api.py`
- `frontend/src/components/quality/QualityAdvisorView.tsx`

### Files Updated
- `backend/app/api/v1/router.py`
- `frontend/src/lib/api.ts`
- `frontend/src/components/layout/AppShell.tsx`
- `frontend/src/components/dashboard/DashboardView.tsx`
- `frontend/src/components/website/LandingPage.tsx`
- `frontend/src/App.tsx`
- `README.md`, `docs/architecture.md`, `docs/API-documentation.md`, `docs/development-roadmap.md`, `docs/implementation-log.md`

### Verification Results
- `backend\.venv\Scripts\pytest.exe -v backend\tests`: `80 passed` in `2.54s` (0 failed, 0 skipped)
- `backend\.venv\Scripts\ruff.exe check backend`: `All checks passed!`
- `npm run build --prefix frontend`: `tsc -b && vite build` succeeded (`1621` modules transformed in `19.75s`, zero warnings)
