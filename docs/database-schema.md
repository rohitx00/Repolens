# RepoLens — Database Schema

Managed via SQLAlchemy 2.0 ORM (`backend/app/models/`) and Alembic (`backend/alembic/versions/0001_initial_schema.py`).

## PostgreSQL Extensions

- `vector` (`pgvector`) — enabled in migration `0001_initial_schema`.

## Tables

### 1. `repositories`
Stores submitted GitHub repositories and analysis lifecycle tracking.
- `id` (`UUID`, PK)
- `owner` (`VARCHAR(255)`, NOT NULL)
- `name` (`VARCHAR(255)`, NOT NULL) — unique pair `(owner, name)`
- `full_name` (`VARCHAR(512)`, UNIQUE, NOT NULL)
- `url` (`VARCHAR(1024)`, NOT NULL)
- `description` (`TEXT`, NULL)
- `default_branch` (`VARCHAR(255)`, NOT NULL)
- `analyzed_commit_sha` (`VARCHAR(64)`, NULL)
- `analysis_status` (`VARCHAR(32)`, CHECK in `pending | cloning | parsing | indexing | ready | failed`)
- `error_message` (`TEXT`, NULL)
- `primary_language` (`VARCHAR(100)`, NULL)
- `total_files` (`INTEGER`, NOT NULL)
- `total_size_bytes` (`BIGINT`, NOT NULL)
- `last_analyzed_at` (`TIMESTAMPTZ`, NULL)
- `created_at`, `updated_at` (`TIMESTAMPTZ`, NOT NULL)

### 2. `repository_files`
Tracks discovered files within a repository.
- `id` (`UUID`, PK)
- `repository_id` (`UUID`, FK → `repositories.id` ON DELETE CASCADE)
- `file_path` (`VARCHAR(1024)`, NOT NULL) — unique pair `(repository_id, file_path)`
- `file_name` (`VARCHAR(255)`, NOT NULL)
- `extension` (`VARCHAR(64)`, NULL)
- `language` (`VARCHAR(100)`, NULL)
- `size_bytes` (`BIGINT`, NOT NULL)
- `line_count` (`INTEGER`, NOT NULL)
- `content_hash` (`VARCHAR(64)`, NULL)
- `is_ignored` (`BOOLEAN`, NOT NULL)
- `ignore_reason` (`VARCHAR(255)`, NULL)
- `created_at`, `updated_at`

### 3. `code_symbols`
Hierarchical structural entities extracted from source files.
- `id` (`UUID`, PK)
- `repository_id` (`UUID`, FK → `repositories.id` ON DELETE CASCADE)
- `file_id` (`UUID`, FK → `repository_files.id` ON DELETE CASCADE)
- `parent_symbol_id` (`UUID`, self-FK → `code_symbols.id` ON DELETE CASCADE, NULL)
- `symbol_type` (`VARCHAR(32)`, CHECK in `file | module | class | function | method | interface | endpoint | variable`)
- `name` (`VARCHAR(255)`, NOT NULL)
- `qualified_name` (`VARCHAR(1024)`, NOT NULL)
- `start_line`, `end_line` (`INTEGER`, CHECK `start_line >= 1 AND end_line >= start_line`)
- `signature` (`TEXT`, NULL)
- `docstring` (`TEXT`, NULL)
- `is_exported` (`BOOLEAN`, NOT NULL)
- `metadata_json` (`JSONB`, NULL)
- `created_at`, `updated_at`

### 4. `code_relationships`
Directed graph edges between symbols (supports multi-caller graphs, shared callees, and async edges).
- `id` (`UUID`, PK)
- `repository_id` (`UUID`, FK → `repositories.id` ON DELETE CASCADE)
- `source_symbol_id` (`UUID`, FK → `code_symbols.id` ON DELETE CASCADE)
- `target_symbol_id` (`UUID`, FK → `code_symbols.id` ON DELETE CASCADE)
- `relationship_type` (`VARCHAR(32)`, CHECK in `imports | calls | inherits | implements | awaits | routes_to | depends_on`)
- `confidence_level` (`VARCHAR(32)`, CHECK in `statically_confirmed | inferred`)
- `is_async` (`BOOLEAN`, NOT NULL)
- `call_site_file_id` (`UUID`, FK → `repository_files.id` ON DELETE SET NULL, NULL)
- `call_site_line` (`INTEGER`, NULL)
- `metadata_json` (`JSONB`, NULL)
- `created_at`, `updated_at`

### 5. `code_chunks`
Code and documentation chunks for hybrid semantic + keyword RAG retrieval.
- `id` (`UUID`, PK)
- `repository_id` (`UUID`, FK → `repositories.id` ON DELETE CASCADE)
- `file_id` (`UUID`, FK → `repository_files.id` ON DELETE CASCADE)
- `symbol_id` (`UUID`, FK → `code_symbols.id` ON DELETE SET NULL, NULL)
- `chunk_index` (`INTEGER`, NOT NULL)
- `chunk_type` (`VARCHAR(32)`, CHECK in `code | docstring | documentation | config`)
- `start_line`, `end_line` (`INTEGER`, CHECK `start_line >= 1 AND end_line >= start_line`)
- `content` (`TEXT`, NOT NULL)
- `token_count` (`INTEGER`, NOT NULL)
- `embedding` (`VECTOR(768)`, NULL — sized for Jina Embeddings v2 Base Code)
- `search_vector` (`TSVECTOR`, NULL — indexed with GIN `ix_code_chunks_search_vector`)
- `created_at`, `updated_at`

### 6. `chat_sessions` & 7. `chat_messages`
- `chat_sessions`: `id` (`UUID`, PK), `repository_id` (`UUID`, FK → `repositories.id` ON DELETE CASCADE), `title` (`VARCHAR(255)`), `created_at`, `updated_at`.
- `chat_messages`: `id` (`UUID`, PK), `session_id` (`UUID`, FK → `chat_sessions.id` ON DELETE CASCADE), `role` (`user | assistant`), `content` (`TEXT`), `citations` (`JSONB`), `created_at`, `updated_at`.
