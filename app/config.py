"""Application configuration loaded strictly from environment variables."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed runtime settings for Lost & Found Detective."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Lost & Found Detective"
    app_env: str = "development"
    demo_mode: bool = False
    log_level: str = "INFO"

    gcp_project_id: str = ""
    gcp_region: str = "asia-south1"
    gemini_location: str = "global"
    gemini_model: str = "gemini-2.5-flash"
    gemini_embedding_model: str = "text-embedding-004"

    service_url: str = ""
    gcs_bucket: str = ""
    tasks_queue: str = ""
    tasks_location: str = "asia-south1"
    tasks_invoker_sa: str = ""

    firebase_api_key: str = ""
    firebase_auth_domain: str = ""
    firebase_project_id: str = ""
    firebase_app_id: str = ""


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
