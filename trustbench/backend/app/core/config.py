"""Environment-driven application configuration."""

from functools import lru_cache
from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "TrustBench"
    app_env: str = "development"
    app_version: str = "0.1.0"
    log_level: str = "INFO"
    database_path: str = "trustbench_experiments.db"

    # Comma-separated list of allowed CORS origins
    cors_origins: str = "http://localhost:3000,http://localhost:5173"
    trust_proxy_headers: bool = False

    # Resource limits for image uploads
    max_upload_bytes: int = Field(default=10 * 1024 * 1024, ge=1024)
    max_image_width: int = Field(default=8000, ge=64)
    max_image_height: int = Field(default=8000, ge=64)
    max_image_pixels: int = Field(default=40_000_000, ge=4096)

    # Configurable quality engine thresholds
    blur_poor_threshold: float = Field(default=50.0, gt=0.0)
    blur_good_threshold: float = Field(default=150.0, gt=0.0)
    brightness_low_threshold: float = Field(default=55.0, ge=0.0, le=255.0)
    brightness_high_threshold: float = Field(default=205.0, ge=0.0, le=255.0)
    contrast_low_threshold: float = Field(default=30.0, ge=0.0)
    min_recommended_width: int = Field(default=480, ge=1)
    min_recommended_height: int = Field(default=480, ge=1)

    # Authentication & session settings
    auth_secret_key: str = ""
    access_token_expire_minutes: int = Field(default=15, ge=1)
    refresh_token_expire_days: int = Field(default=7, ge=1)
    cookie_secure: bool = False
    cookie_samesite: str = "lax"

    @model_validator(mode="after")
    def _validate_production_secrets(self) -> "Settings":
        if self.app_env.lower() == "production" and len(self.auth_secret_key.strip()) < 32:
            raise ValueError("AUTH_SECRET_KEY must be set (>= 32 chars) in production.")
        return self

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
