from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "KathaRuPustaka"
    app_env: Literal["development", "test", "staging", "production"] = "development"
    release_commit: str = "local"
    operator_token: str = ""
    allowed_origins: str = ""
    max_recording_duration_seconds: int = 10800
    data_dir: Path = Path("./data")
    database_url: str = ""
    max_upload_mb: int = 500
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
if not settings.database_url:
    settings.database_url = "sqlite:///" + str(settings.data_dir / "katharupustaka.db")
