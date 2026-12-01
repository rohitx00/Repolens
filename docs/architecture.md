# RepoLens — System Architecture

## 1. Architectural Style

RepoLens is built as a **modular monolith** to preserve strict separation of concerns across frontend, API, ingestion, static analysis, persistence, and RAG without premature microservice overhead.

## 2. High-Level Component Diagram

```text
+---------------------------------------------------------------+
|                Frontend (React + Vite + Tailwind)             |
|   LandingPage | Dashboard | Repositories | Code Explorer       |
|   Architecture | Dependency Graph | Execution Flow | Chat       |
|   Contribution Insights | Quality & Refactor (Nginx SPA proxy)  |
+-------------------------------+-------------------------------+
                                | REST / JSON (/api/v1)
+-------------------------------v-------------------------------+
|                  Backend API (FastAPI Monolith)               |
|  core/ (config, database, logging) + security headers mw      |
|  api/v1/ (health, repositories, analysis, chat, contribution, |
|           quality)                                            |
|  models/ (SQLAlchemy 2.0 ORM)                                 |
|  modules/ingestion/ (Phase 2: URL guard, GitHub, git, scanner)|
|  modules/analysis/ (Phase 3-4: Tree-sitter AST, graph, flow)  |
|  modules/rag/ (Phase 5 & 7: chunker, Jina, RRF, Groq, eval)   |
|  modules/contribution/ (Phase 6: guidelines, task impact)     |
|  modules/quality/ (Phase 8: complexity, cycles, dead code)    |
+-------------------------------+-------------------------------+
                                | SQLAlchemy + psycopg + Alembic
+-------------------------------v-------------------------------+
|             PostgreSQL 16 + pgvector + FTS (TSVECTOR)         |
|  repositories | repository_files | code_symbols               |
|  code_relationships | code_chunks | chat_sessions/messages    |
+---------------------------------------------------------------+
```

## 3. Core Design Decisions

1. **General Directed Relationship Graph (`code_relationships`):**
   Execution flows and dependencies are modeled as a directed graph supporting multiple callers, shared targets, async edges (`is_async`), and explicit evidence classification (`statically_confirmed` vs `inferred`).
2. **Hybrid RAG Storage (`code_chunks`):**
   A single table unifies vector embeddings (`VECTOR(768)` for Jina Embeddings v2 Base Code) and PostgreSQL Full-Text Search (`TSVECTOR` with GIN index) alongside exact file/line boundaries.
3. **Commit-Level Version Consistency (`analyzed_commit_sha`):**
   Every analyzed repository tracks the exact commit hash so files, symbols, graphs, chunks, and citations stay consistent.
4. **Untrusted Repository Isolation:**
   Repository files are treated strictly as untrusted data. No arbitrary repository code or install/build script is ever executed.
