import os
import secrets
from functools import lru_cache
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "DevFlow Real-Time Engineering Platform"
    environment: str = Field(default="development")
    app_secret_key: str = Field(default="")
    database_url: str = Field(default="sqlite:///./data/devflow.db")
    allowed_origins_raw: str = Field(
        default="http://localhost:5175,http://127.0.0.1:5175,http://localhost:5173,http://127.0.0.1:5173"
    )
    access_token_expire_minutes: int = Field(default=60 * 12)
    rate_limit_requests: int = Field(default=150)
    rate_limit_window_seconds: int = Field(default=60)

    @property
    def allowed_origins(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins_raw.split(",") if o.strip() and o.strip() != "*"]

    @property
    def jwt_secret(self) -> str:
        if self.app_secret_key:
            return self.app_secret_key
        if self.environment.lower() == "production":
            raise RuntimeError("APP_SECRET_KEY must be set in production")
        return _EPHEMERAL_DEV_SECRET


_EPHEMERAL_DEV_SECRET = os.environ.get("APP_SECRET_KEY") or secrets.token_urlsafe(48)


@lru_cache
def get_settings() -> Settings:
    return Settings()
