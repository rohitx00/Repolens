# RepoLens — Security Specification

## 1. Threat Model & Core Mandates

All ingested repository files, metadata, comments, and documentation are **untrusted input**.

## 2. Mandatory Controls

1. **Zero Arbitrary Code Execution:** Never run `npm install`, `pip install`, `make`, build hooks, git hooks, or test suites from analyzed repositories.
2. **GitHub URL Validation & SSRF Prevention (Phase 2+):**
   - Accept only validated `https://github.com/<owner>/<repo>` URLs.
   - Reject private IP literals, localhost, non-HTTPS schemes, and arbitrary redirects.
3. **Path Traversal Prevention (Phase 2+):**
   - Normalize and verify every file path stays strictly within the repository sandbox directory; reject symlinks escaping the root.
4. **Resource Limits (Configured in `app/core/config.py`):**
   - `MAX_REPO_SIZE_MB=200`
   - `MAX_FILE_SIZE_KB=512`
   - `MAX_FILES_PER_REPO=10000`
   - `ANALYSIS_TIMEOUT_SECONDS=300`
5. **Credential Isolation:**
   - API keys (`GROQ_API_KEY`, `GEMINI_API_KEY`, `GITHUB_TOKEN`, `DATABASE_URL`) are loaded exclusively via backend environment variables and never committed (`.env` is gitignored) or exposed to repository-processing payloads. Gemini API key is passed via `x-goog-api-key` header (never in URL query strings).
6. **Prompt Injection Defense & Grounding (Phase 5+):**
   - Wrap retrieved code/documentation chunks as untrusted data blocks in LLM prompts.
   - Enforce strict source citations (`file_path`, `start_line`–`end_line`) and distinguish `statically_confirmed` vs `inferred` relationships.
7. **Runtime & HTTP Hardening (Phase 7):**
   - Attach `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Permissions-Policy`, and `Cache-Control: no-store` on `/api/v1/*` routes (both FastAPI and Nginx).
   - Reject symlinks uniformly across `file_scanner.py`, `safe_read_repository_file`, `analysis/service.py`, `rag/indexer.py`, and `guidelines_analyzer.py`.
   - Sanitize persisted failure messages to redact API tokens, database URLs, and host filesystem workspace paths.
   - Enforce end-to-end `ANALYSIS_TIMEOUT_SECONDS` deadlines across cloning, scanning, and AST extraction, plus step caps on cyclic/dense execution-flow graphs.
