"""Application configuration loaded from environment variables."""

from functools import lru_cache
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Centralized settings for SmartFace Attend - BVRIT."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "SmartFace Attend - BVRIT"
    APP_ENV: str = "development"
    APP_DEBUG: bool = True
    API_V1_PREFIX: str = "/api/v1"
    DISPLAY_TIMEZONE: str = "Asia/Kolkata"

    # Database (Supabase PostgreSQL via DATABASE_URL OR MongoDB Atlas)
    MONGODB_URI: str = ""
    MONGODB_DB_NAME: str = "smartface_bvrit"
    DATABASE_URL: str = ""
    SUPABASE_DB_URL: str = ""
    SUPABASE_URL: str = ""
    SUPABASE_SERVICE_ROLE_KEY: str = ""

    # Security & Sessions
    JWT_SECRET_KEY: str = "dev-only-insecure-secret-change-in-production"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 480
    COOKIE_NAME: str = "smartface_session"
    COOKIE_SECURE: bool = False
    COOKIE_SAMESITE: str = "lax"

    # CORS
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Initial Provisioned Accounts (bootstrap)
    BOOTSTRAP_ADMIN_EMAIL: str = "sysadmin@bvrit.ac.in"
    BOOTSTRAP_ADMIN_PASSWORD: str = "Admin@BVRIT2026!"
    BOOTSTRAP_HOD_EMAIL: str = "hod.aiml@bvrit.ac.in"
    BOOTSTRAP_HOD_PASSWORD: str = "HodAiml@BVRIT2026!"
    BOOTSTRAP_HOD_BRANCH: str = "AIML"

    # Geofencing & GPS
    DEFAULT_GPS_ACCURACY_THRESHOLD_METERS: float = 35.0
    MAX_ACCEPTABLE_GPS_ACCURACY_METERS: float = 75.0

    # Student Email Policy
    ALLOWED_STUDENT_EMAIL_DOMAIN: str = "bvrit.ac.in"
    REQUIRE_STUDENT_OTP: bool = True

    # Email Provider Adapter (Phase 4)
    EMAIL_PROVIDER: str = "unconfigured"
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    EMAIL_FROM: str = "noreply@bvrit.ac.in"

    # Biometric Face/Liveness Adapter (Phase 5)
    FACE_VERIFICATION_PROVIDER: str = "unconfigured"
    FACE_MATCH_THRESHOLD: float = 0.78

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def postgres_dsn(self) -> str:
        for raw in (self.DATABASE_URL, self.SUPABASE_DB_URL):
            cleaned = raw.strip()
            if cleaned.startswith(("postgresql://", "postgres://")) and "REPLACE_WITH" not in cleaned:
                return cleaned
        return ""

    @property
    def is_postgres_configured(self) -> bool:
        return bool(self.postgres_dsn)

    @property
    def is_mongodb_configured(self) -> bool:
        uri = (self.MONGODB_URI or "").strip()
        return bool(uri) and "REPLACE_WITH_" not in uri


@lru_cache()
def get_settings() -> Settings:
    return Settings()
