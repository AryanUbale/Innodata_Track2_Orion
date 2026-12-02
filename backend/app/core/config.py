"""Application settings loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Central configuration for SiteGuard AI."""

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "SITEGUARD AI"
    app_version: str = "0.1.0"

    # Model provider credentials (never hardcoded)
    gemini_api_key: str | None = None
    openai_api_key: str | None = None
    anthropic_api_key: str | None = None

    default_gemini_model: str = "gemini-3.5-flash-lite"

    # Storage paths
    data_dir: Path = PROJECT_ROOT / "datasets"
    experiments_dir: Path = PROJECT_ROOT / "experiments"
    db_path: Path = PROJECT_ROOT / "siteguard.db"

    def ensure_directories(self) -> None:
        """Create required data and experiment directories if absent."""
        for sub in (
            self.data_dir,
            self.data_dir / "generated",
            self.data_dir / "annotations",
            self.data_dir / "manifests",
            self.experiments_dir,
        ):
            sub.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    settings = Settings()
    settings.ensure_directories()
    return settings
