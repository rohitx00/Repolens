# RepoLens — Software Design Document (SDD)

## 1. Backend Module Design

### 1.1 `app/core/`
- `config.py`: `Settings` (`pydantic-settings`) loading `.env` from repo root or `backend/`, validating log level and exposing typed CORS and resource limits.
- `database.py`: SQLAlchemy engine with `pool_pre_ping=True`, `SessionLocal`, `get_db` dependency, and `check_database_health()` probing PostgreSQL and `pg_extension` for `vector`.
- `logging.py`: Standardized stdout logging formatter.

### 1.2 `app/models/`
- `base.py`: `DeclarativeBase` with deterministic Alembic `NAMING_CONVENTION`, `UUIDPrimaryKeyMixin`, and `TimestampMixin`.
- `repository.py`: `Repository` and `RepositoryFile`.
- `code_graph.py`: `CodeSymbol` and `CodeRelationship`.
- `code_chunk.py`: `CodeChunk` (768-dim `Vector` + `TSVECTOR` + GIN index).
- `chat.py`: `ChatSession` and `ChatMessage`.

### 1.3 `app/api/v1/`
- `router.py`: Aggregates versioned route modules under `/api/v1`.
- `health.py`: Liveness (`GET /api/v1/health`) and PostgreSQL/`pgvector` readiness (`GET /api/v1/health/db`).

## 2. Frontend Module Design

- `src/components/layout/AppShell.tsx`: Dark-first workspace shell with persistent sidebar navigation, phase indicators, and request (blue) / response (green) legend.
- `src/components/ui/`: Reusable shadcn/ui-aligned primitives (`Button`, `Badge`, `Card`).
- `src/lib/api.ts`: Typed API client reading `VITE_API_BASE_URL` (proxied via Vite in local development).
- `src/App.tsx`: Phase 1 system foundation view displaying live backend/database health and foundational schema overview.

## 3. Coding Standards

- Python 3.12+ type annotations, Ruff lint compliance (`E`, `F`, `I`, `UP`, `B`), docstrings on modules/functions/classes.
- TypeScript `strict: true`, `noUnusedLocals`, `noUnusedParameters`, `@/*` path alias.
