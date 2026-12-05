from typing import Optional

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "JobRadar AI"
    app_env: str = "development"
    database_url: str = (
        "postgresql+psycopg://jobradar:jobradar_dev_password@localhost:5432/jobradar"
    )
    cors_origins: str = "http://localhost:5173"

    # AI Provider Configuration (Stage 4.3)
    ai_provider: str = "openai"
    ai_model: str = "gpt-4o-mini"
    ai_api_key: Optional[str] = None
    ai_base_url: str = "https://api.openai.com/v1"
    ai_timeout_seconds: float = 30.0
    ai_max_retries: int = 2

    model_config = SettingsConfigDict(
        env_file="../.env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
