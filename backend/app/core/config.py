"""Application settings loaded from environment variables.

All secrets are read from the environment (or a local ``.env`` file) and are
never hardcoded. Paths are resolved relative to the repository root so the
same configuration works for local development and container deployments.
"""

from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


_BACKEND_ROOT = Path(__file__).resolve().parents[2]
# Locally the backend lives in <repo>/backend; in the container it is /app.
PROJECT_ROOT = _BACKEND_ROOT.parent if _BACKEND_ROOT.name == "backend" else _BACKEND_ROOT


def _default_origins() -> str:
    return "http://localhost:3000,http://127.0.0.1:3000"


class Settings(BaseSettings):
    """Central configuration for SiteGuard AI."""

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "SITEGUARD AI"
    app_version: str = "1.0.0"
    environment: str = Field(
        default="development",
        validation_alias=AliasChoices("SITEGUARD_ENVIRONMENT", "ENVIRONMENT"),
    )

    # Model provider credentials (never hardcoded)
    gemini_api_key: str | None = None
    openai_api_key: str | None = None
    anthropic_api_key: str | None = None

    default_gemini_model: str = "gemini-3.5-flash-lite"

    # Optional write protection. When set, mutating endpoints require the
    # X-API-Key header. Read-only endpoints remain open for the dashboard.
    api_key: str | None = Field(
        default=None,
        validation_alias=AliasChoices("SITEGUARD_API_KEY", "SITEGUARD_WRITE_KEY"),
    )

    # Comma-separated list of allowed browser origins.
    cors_origins: str = Field(
        default_factory=_default_origins,
        validation_alias=AliasChoices("SITEGUARD_CORS_ORIGINS", "CORS_ORIGINS"),
    )

    # Concurrency and abuse protection for expensive generation/evaluation work.
    max_concurrent_jobs: int = Field(default=2, ge=1, le=8)
    rate_limit_per_minute: int = Field(default=30, ge=0, le=1000)

    # Storage paths
    data_dir: Path = Field(
        default=PROJECT_ROOT / "datasets",
        validation_alias=AliasChoices("SITEGUARD_DATA_DIR", "DATA_DIR"),
    )
    experiments_dir: Path = Field(
        default=PROJECT_ROOT / "experiments",
        validation_alias=AliasChoices("SITEGUARD_EXPERIMENTS_DIR", "EXPERIMENTS_DIR"),
    )
    db_path: Path = Field(
        default=PROJECT_ROOT / "siteguard.db",
        validation_alias=AliasChoices("SITEGUARD_DB_PATH", "DB_PATH"),
    )

    @field_validator("db_path", mode="before")
    @classmethod
    def _normalize_db_url(cls, value: object) -> object:
        """Accept legacy ``sqlite:///path`` values as plain filesystem paths."""
        if isinstance(value, str):
            cleaned = value.strip()
            for prefix in ("sqlite:///", "sqlite://"):
                if cleaned.startswith(prefix):
                    return cleaned[len(prefix) :]
            return cleaned
        return value

    @model_validator(mode="after")
    def _resolve_relative_paths(self) -> "Settings":
        """Anchor relative storage paths to the backend root, not the shell CWD.

        This keeps ``../datasets`` style entries in ``.env`` correct whether the
        server is launched from the repository root or from ``backend/``.
        """
        for name in ("data_dir", "experiments_dir", "db_path"):
            value = getattr(self, name)
            if not value.is_absolute():
                setattr(self, name, (_BACKEND_ROOT / value).resolve())
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        """Return the configured CORS origins as a clean list."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def is_production(self) -> bool:
        return self.environment.lower() in {"production", "prod", "staging"}

    def ensure_directories(self) -> None:
        """Create required data and experiment directories if absent."""
        for sub in (
            self.data_dir,
            self.data_dir / "generated",
            self.data_dir / "annotations",
            self.data_dir / "manifests",
            self.experiments_dir,
            self.db_path.parent,
        ):
            sub.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    settings = Settings()
    settings.ensure_directories()
    return settings
