"""Application settings loaded from environment variables."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_DIR = Path(__file__).resolve().parents[2]
_ROOT_DIR = _BACKEND_DIR.parent


class Settings(BaseSettings):
    """Typed application configuration for RepoLens."""

    model_config = SettingsConfigDict(
        env_file=(_ROOT_DIR / ".env", _BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application metadata
    app_name: str = Field(default="RepoLens")
    app_env: str = Field(default="development")
    app_version: str = Field(default="0.1.0")
    log_level: str = Field(default="INFO")
    api_v1_prefix: str = Field(default="/api/v1")

    # Server & CORS
    backend_host: str = Field(default="127.0.0.1")
    backend_port: int = Field(default=8000, ge=1, le=65535)
    cors_origins: str = Field(default="http://localhost:5173,http://127.0.0.1:5173")

    # Database
    database_url: str = Field(
        default="postgresql+psycopg://repolens:repolens_dev_password@localhost:5432/repolens"
    )

    # Security & resource limits (used by Phase 2+ ingestion/analysis)
    max_repo_size_mb: int = Field(default=200, ge=1, le=2048)
    max_file_size_kb: int = Field(default=512, ge=1, le=10240)
    max_files_per_repo: int = Field(default=10000, ge=1, le=100000)
    analysis_timeout_seconds: int = Field(default=300, ge=10, le=3600)

    # Repository ingestion settings
    github_token: str = Field(default="")
    repos_work_dir: str = Field(default="data/repos")

    # Phase 5: RAG & AI Codebase Chat settings
    groq_api_key: str = Field(default="")
    groq_model: str = Field(default="openai/gpt-oss-120b")
    gemini_api_key: str = Field(default="")
    gemini_fallback_model: str = Field(default="gemini-2.5-flash")
    jina_embedding_model: str = Field(default="jinaai/jina-embeddings-v2-base-code")
    embedding_batch_size: int = Field(default=4, ge=1, le=128)
    embedding_max_seq_length: int = Field(default=512, ge=128, le=8192)
    rag_top_k: int = Field(default=8, ge=1, le=30)
    rag_max_context_chunks: int = Field(default=10, ge=1, le=30)

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, value: str) -> str:
        allowed = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        normalized = value.upper().strip()
        if normalized not in allowed:
            raise ValueError(f"log_level must be one of {sorted(allowed)}")
        return normalized

    @property
    def cors_origins_list(self) -> list[str]:
        """Parse comma-separated CORS origins into a clean list."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def repos_work_path(self) -> Path:
        """Resolve repository workspace directory relative to backend root."""
        configured = Path(self.repos_work_dir)
        if configured.is_absolute():
            return configured
        return (_BACKEND_DIR / configured).resolve()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
