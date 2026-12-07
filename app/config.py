from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "KathaRuPustaka"
    app_env: Literal["development", "test", "staging", "production"] = "development"
    data_backend: Literal["local", "supabase"] = "local"
    supabase_url: str = ""
    supabase_publishable_key: str = ""
    supabase_secret_key: str = ""
    workspace_signing_key: str = ""
    storage_part_bytes: int = 6 * 1024 * 1024
    max_stored_bytes: int = 850 * 1024 * 1024
    max_concurrent_jobs: int = 1
    release_commit: str = "local"
    operator_token: str = ""
    allowed_origins: str = ""
    max_recording_duration_seconds: int = 10800
    data_dir: Path = Path("./data")
    database_url: str = ""
    max_upload_mb: int = 2048
    chunk_target_seconds: int = 24
    chunk_overlap_seconds: int = 3
    sarvam_api_key: str = ""
    sarvam_api_base: str = "https://api.sarvam.ai"
    sarvam_llm_model: str = "sarvam-105b"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def upload_dir(self) -> Path:
        return self.data_dir / "recordings"

    @property
    def working_dir(self) -> Path:
        return self.data_dir / "work"


settings = Settings()
if settings.database_url.startswith("postgres") and settings.data_backend != "supabase":
    raise ValueError("A PostgreSQL database requires DATA_BACKEND=supabase; unauthenticated local mode cannot use a cloud database.")
if not settings.database_url:
    settings.database_url = "sqlite:///" + str(settings.data_dir / "katharupustaka.db")


def refresh_provider_settings():
    """Read locally updated provider credentials without interrupting active work."""
    refreshed=Settings()
    settings.sarvam_api_key=refreshed.sarvam_api_key
    settings.sarvam_api_base=refreshed.sarvam_api_base
    settings.sarvam_llm_model=refreshed.sarvam_llm_model
