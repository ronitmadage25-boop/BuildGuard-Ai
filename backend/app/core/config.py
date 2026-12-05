from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Application settings loaded privately from backend/.env or environment."""

    app_name: str = "BuildGuard AI Backend"
    app_env: str = "development"
    api_v1_prefix: str = "/api/v1"
    host: str = "0.0.0.0"
    port: int = 8000
    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    database_url: str = ""
    test_database_url: str = ""

    jwt_secret_key: str = ""
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 14

    login_rate_limit_attempts: int = 5
    login_rate_limit_window_seconds: int = 300
    activation_token_expire_hours: int = 24
    password_reset_token_expire_minutes: int = 30

    storage_backend: str = "local"
    local_storage_dir: str = str(BACKEND_ROOT / "storage" / "uploads")
    max_upload_size_bytes: int = 5 * 1024 * 1024
    allowed_image_mime_types: list[str] = [
        "image/jpeg",
        "image/png",
        "image/webp",
    ]
    booking_reservation_ttl_hours: int = 48

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
