"""Runtime configuration settings for the Image Toolkit API."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    port: int = 8023
    allowed_origins: str = "http://localhost:3000"
    max_upload_bytes: int = 15_728_640
    max_image_pixels: int = 25_000_000
    max_trace_dimension: int = 2048


@lru_cache
def get_settings() -> Settings:
    """Return a cached application settings instance."""
    # Cache settings so environment parsing happens once per process.
    return Settings()
