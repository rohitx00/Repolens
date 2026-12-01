# RepoLens — Development Roadmap

| Phase | Title | Status | Key Deliverables |
| --- | --- | --- | --- |
| **Phase 1** | Project Foundation and System Design | Completed | Modular FastAPI backend, PostgreSQL + `pgvector` schema & Alembic `0001`, React/Vite/Tailwind/shadcn/ui dark-first shell, health checks, 9 core docs |
| **Phase 2** | GitHub Repository Ingestion | Completed | URL validation & SSRF defense, GitHub REST API metadata pre-flight, safe shallow git clone, language detection & ignore filtering, status tracking, repository & file inspection API/UI |
| **Phase 3** | Static Code Analysis | Completed | Tree-sitter AST parsing (Python, JS, JSX, TS, TSX), symbols & endpoints extraction, import/inheritance/call resolution (`statically_confirmed` vs `inferred`), knowledge graph API & symbol inspector |
| **Phase 4** | Interactive Codebase Visualization | Completed | Hierarchical Code Explorer tree + source viewer, React Flow Architecture & Dependency graphs, Tree-based Execution Flow with blue request & green return animations, node-to-source sync |
| **Phase 5** | RAG-Based Codebase Chat | Completed | Code-aware chunker, local Jina v2 Base Code embeddings (`pgvector`), PostgreSQL FTS + RRF + code-graph hybrid retrieval, Groq grounded answers with citation validation, persistent chat sessions & UI |
| **Phase 6** | Contribution Intelligence | Implemented | Contribution guideline parsing, task-to-file mapping, affected dependency & test impact analysis |
| **Phase 7** | Security, Testing and Deployment | Completed | HTTP security headers, symlink/error sanitization, pipeline deadlines, security & resource stress suites, RAG retrieval/grounding evaluator, Docker packaging & CI |
| **Phase 8** | Code Quality & Refactoring Advisor | Completed | Maintainability scoring, complexity hotspots, circular import/coupling smells, inferred dead-code hints, and interactive refactoring plans |
