from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Settings come from SHOPLENS_* environment variables, or a local .env file."""

    model_config = SettingsConfigDict(env_prefix="SHOPLENS_", env_file=".env", extra="ignore")

    data_dir: Path = Path("data")
    ttl_hours: int = 24

    max_file_bytes: int = 10 * 1024 * 1024
    max_rows: int = 50_000

    model: str = "claude-opus-5-6"
    effort: str = "low"
    # A ceiling on spend: each free-form question is one or two paid AI calls.
    max_questions_per_day: int = 100


settings = Settings()
